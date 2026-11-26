"""Monthly roster generation and independent validation for SmartRoster."""
from __future__ import annotations
from collections import defaultdict
from datetime import date, timedelta
import calendar
import sqlite3
import pandas as pd
from database import get_connection
from demand import build_monthly_demand


def _date_range(start: date, end: date):
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


def _ensure_roster_tables(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS roster_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        year INTEGER NOT NULL,
        month INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        status TEXT NOT NULL DEFAULT 'GENERATED',
        UNIQUE(year, month)
    );
    CREATE TABLE IF NOT EXISTS roster_assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        roster_run_id INTEGER NOT NULL,
        work_date TEXT NOT NULL,
        brand_process_id INTEGER NOT NULL,
        employee_id INTEGER,
        slot_number INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('ASSIGNED','UNFILLED')),
        reason TEXT DEFAULT '',
        FOREIGN KEY(roster_run_id) REFERENCES roster_runs(id) ON DELETE CASCADE,
        FOREIGN KEY(brand_process_id) REFERENCES brand_processes(id),
        FOREIGN KEY(employee_id) REFERENCES employees(id),
        UNIQUE(roster_run_id, work_date, brand_process_id, slot_number)
    );
    CREATE INDEX IF NOT EXISTS idx_roster_date_employee
      ON roster_assignments(roster_run_id, work_date, employee_id);
    """)


def generate_monthly_roster(year: int, month: int) -> int:
    """Generate or replace a month. Returns roster_run_id; never silently drops demand."""
    if month < 1 or month > 12:
        raise ValueError("Month must be between 1 and 12")
    demand = build_monthly_demand(year, month)
    if demand.empty:
        raise ValueError("No brand-process demand is configured. Add assignments first.")

    with get_connection() as conn:
        _ensure_roster_tables(conn)
        employees = conn.execute("""
            SELECT e.id, e.employee_code, e.full_name, e.active,
                   ep.preferred_weekly_off, COALESCE(ep.max_consecutive_days,6) AS max_consecutive_days
            FROM employees e LEFT JOIN employee_preferences ep ON ep.employee_id=e.id
            WHERE e.active=1 ORDER BY e.employee_code
        """).fetchall()
        if not employees:
            raise ValueError("No active employees are available.")
        employee_by_id = {r['id']: r for r in employees}
        assignments = conn.execute("""
            SELECT a.employee_id, a.brand_process_id, a.assignment_type
            FROM assignments a JOIN employees e ON e.id=a.employee_id
            WHERE a.active=1 AND e.active=1
        """).fetchall()
        eligible = defaultdict(list)
        for a in assignments:
            if a['assignment_type'] == 'PRIMARY':
                eligible[a['brand_process_id']].append(a['employee_id'])
        leaves = conn.execute("""
            SELECT employee_id,start_date,end_date FROM leaves WHERE status='APPROVED'
        """).fetchall()
        leave_ranges = defaultdict(list)
        for row in leaves:
            leave_ranges[row['employee_id']].append((date.fromisoformat(row['start_date']), date.fromisoformat(row['end_date'])))
        comp = conn.execute("SELECT employee_id,comp_off_date FROM comp_offs WHERE status='APPROVED'").fetchall()
        comp_dates = {(r['employee_id'], r['comp_off_date']) for r in comp}

        # Replace existing month in one transaction.
        conn.execute("DELETE FROM roster_runs WHERE year=? AND month=?", (year, month))
        run_id = conn.execute("INSERT INTO roster_runs(year,month) VALUES(?,?)", (year, month)).lastrowid
        workload = defaultdict(int)
        last_worked = {}
        day_worked = defaultdict(set)
        records = []
        demand_rows = demand[demand['is_operating']].copy()
        for date_text, day_rows in demand_rows.groupby('date', sort=True):
            work_day = date.fromisoformat(date_text)
            slots = []
            for row in day_rows.to_dict('records'):
                bp_id = int(row['brand_process_id'])
                for slot in range(1, int(row['required_staff']) + 1):
                    slots.append((len(eligible[bp_id]), bp_id, slot, row['brand'], row['process']))
            # Scarcer employee pools first; stable order makes runs reproducible.
            slots.sort(key=lambda x: (x[0], x[3], x[4], x[2]))
            used_today = {}  # employee_id -> brand_id; same-brand multi-process work is allowed.
            for _, bp_id, slot, brand, process in slots:
                candidates = []
                for emp_id in eligible[bp_id]:
                    emp = employee_by_id.get(emp_id)
                    if emp is None:
                        continue
                    # A single-resource brand employee may cover multiple processes
                    # for that same brand on a day, but cannot serve two brands at once.
                    brand_id_row = conn.execute("SELECT brand_id FROM brand_processes WHERE id=?", (bp_id,)).fetchone()
                    current_brand_id = int(brand_id_row['brand_id'])
                    if emp_id in used_today and used_today[emp_id] != current_brand_id:
                        continue
                    if (emp_id, date_text) in comp_dates:
                        continue
                    if any(start <= work_day <= end for start, end in leave_ranges[emp_id]):
                        continue
                    # Enforce maximum consecutive working days.
                    streak = 0
                    cursor = work_day - timedelta(days=1)
                    while cursor.isoformat() in day_worked[emp_id]:
                        streak += 1
                        cursor -= timedelta(days=1)
                    max_days = int(emp['max_consecutive_days'] or 6)
                    if streak >= max_days:
                        continue
                    preferred = (emp['preferred_weekly_off'] or '').strip().casefold()
                    is_preferred_off = preferred == work_day.strftime('%A').casefold()
                    # Preferred weekly off is a preference, not a hard block; penalize it.
                    candidates.append((is_preferred_off, workload[emp_id], streak, emp['employee_code'], emp_id))
                if candidates:
                    candidates.sort()
                    emp_id = candidates[0][-1]
                    used_today[emp_id] = current_brand_id
                    workload[emp_id] += 1
                    day_worked[emp_id].add(date_text)
                    records.append((run_id, date_text, bp_id, emp_id, slot, 'ASSIGNED', ''))
                else:
                    reason = 'No eligible primary employee available (leave, comp-off, weekly-off limit, consecutive-day limit, or already allocated).'
                    records.append((run_id, date_text, bp_id, None, slot, 'UNFILLED', reason))
        conn.executemany("""INSERT INTO roster_assignments
            (roster_run_id,work_date,brand_process_id,employee_id,slot_number,status,reason)
            VALUES(?,?,?,?,?,?,?)""", records)
        return run_id


def validate_roster(roster_run_id: int) -> pd.DataFrame:
    """Re-check stored roster against demand and employee constraints independently."""
    issues = []
    with get_connection() as conn:
        _ensure_roster_tables(conn)
        run = conn.execute("SELECT year,month FROM roster_runs WHERE id=?", (roster_run_id,)).fetchone()
        if not run:
            raise ValueError(f"Roster run {roster_run_id} does not exist.")
        demand = build_monthly_demand(run['year'], run['month'])
        actual = conn.execute("""
            SELECT ra.*, e.employee_code, e.full_name, b.name AS brand, pr.name AS process
            FROM roster_assignments ra
            JOIN brand_processes bp ON bp.id=ra.brand_process_id
            JOIN brands b ON b.id=bp.brand_id JOIN processes pr ON pr.id=bp.process_id
            LEFT JOIN employees e ON e.id=ra.employee_id
            WHERE ra.roster_run_id=?
        """, (roster_run_id,)).fetchall()
        rows = [dict(r) for r in actual]
        df = pd.DataFrame(rows)
        # Demand coverage, including explicit unfilled slots.
        for d in demand[demand['is_operating']].to_dict('records'):
            got = [r for r in rows if r['work_date'] == d['date'] and r['brand_process_id'] == int(d['brand_process_id'])]
            assigned = sum(r['status'] == 'ASSIGNED' for r in got)
            required = int(d['required_staff'])
            if assigned < required:
                issues.append({'severity':'ERROR','date':d['date'],'employee':'—','brand':d['brand'],'process':d['process'],
                               'issue':f'Understaffed: {assigned}/{required} assigned.'})
        # One employee cannot cover two slots on the same date.
        if not df.empty:
            assigned_df = df[df['status']=='ASSIGNED']
            for (day, emp_id), group in assigned_df.groupby(['work_date','employee_id']):
                if group['brand'].nunique() > 1:
                    issues.append({'severity':'ERROR','date':day,'employee':group.iloc[0]['employee_code'],
                                   'brand':'Multiple','process':'Multiple','issue':'Employee assigned across multiple brands on the same day.'})
        # Check approved leave and comp-off after generation.
        for r in rows:
            if r['status'] != 'ASSIGNED':
                continue
            day = date.fromisoformat(r['work_date'])
            leave = conn.execute("""SELECT 1 FROM leaves WHERE employee_id=? AND status='APPROVED'
                AND start_date<=? AND end_date>=? LIMIT 1""", (r['employee_id'],r['work_date'],r['work_date'])).fetchone()
            comp = conn.execute("SELECT 1 FROM comp_offs WHERE employee_id=? AND comp_off_date=? AND status='APPROVED' LIMIT 1",
                                (r['employee_id'],r['work_date'])).fetchone()
            if leave or comp:
                issues.append({'severity':'ERROR','date':r['work_date'],'employee':r['employee_code'],'brand':r['brand'],
                               'process':r['process'],'issue':'Assigned during approved leave/comp-off.'})
        # Consecutive-day validation across the month.
        if not df.empty:
            emp_days = df[df['status']=='ASSIGNED'][['employee_id','employee_code','work_date']].drop_duplicates()
            pref = conn.execute("""SELECT e.id,COALESCE(ep.max_consecutive_days,6) AS max_days
                FROM employees e LEFT JOIN employee_preferences ep ON ep.employee_id=e.id""").fetchall()
            max_map = {r['id']:int(r['max_days'] or 6) for r in pref}
            for emp_id, group in emp_days.groupby('employee_id'):
                dates = sorted(date.fromisoformat(x) for x in group['work_date'])
                streak = 1
                for i in range(1,len(dates)):
                    streak = streak + 1 if dates[i] == dates[i-1]+timedelta(days=1) else 1
                    if streak > max_map.get(emp_id,6):
                        issues.append({'severity':'ERROR','date':dates[i].isoformat(),'employee':group.iloc[0]['employee_code'],
                                       'brand':'—','process':'—','issue':f'Exceeds maximum consecutive working days ({max_map.get(emp_id,6)}).'}
                        )
        if not issues:
            issues.append({'severity':'PASS','date':'—','employee':'—','brand':'—','process':'—','issue':'No validation issues found.'})
    return pd.DataFrame(issues, columns=['severity','date','employee','brand','process','issue'])


def get_roster(roster_run_id: int) -> pd.DataFrame:
    with get_connection() as conn:
        _ensure_roster_tables(conn)
        return pd.read_sql_query("""
            SELECT ra.work_date AS date, e.employee_code, e.full_name AS employee,
                   p.name AS pod, b.name AS brand, pr.name AS process,
                   ra.slot_number, ra.status, ra.reason
            FROM roster_assignments ra
            JOIN brand_processes bp ON bp.id=ra.brand_process_id
            JOIN brands b ON b.id=bp.brand_id JOIN processes pr ON pr.id=bp.process_id
            LEFT JOIN employees e ON e.id=ra.employee_id
            LEFT JOIN pods p ON p.id=e.pod_id
            WHERE ra.roster_run_id=?
            ORDER BY ra.work_date,b.name,pr.name,ra.slot_number
        """, conn, params=(roster_run_id,))


def list_roster_runs() -> pd.DataFrame:
    with get_connection() as conn:
        _ensure_roster_tables(conn)
        return pd.read_sql_query("SELECT id,year,month,created_at FROM roster_runs ORDER BY year DESC,month DESC", conn)
