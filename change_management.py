"""Change-impact analysis, safe roster edits and backup substitution."""
from __future__ import annotations
from datetime import date, timedelta
import pandas as pd
from database import get_connection


def _max_days(conn, employee_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(max_consecutive_days,6) AS n FROM employee_preferences WHERE employee_id=?",
        (employee_id,),
    ).fetchone()
    return max(1, int(row["n"] or 6)) if row else 6


def _unavailable(conn, employee_id: int, work_date: str) -> str | None:
    leave = conn.execute(
        """SELECT 1 FROM leaves WHERE employee_id=? AND status='APPROVED'
           AND start_date<=? AND end_date>=? LIMIT 1""",
        (employee_id, work_date, work_date),
    ).fetchone()
    if leave:
        return "Approved leave"
    comp = conn.execute(
        "SELECT 1 FROM comp_offs WHERE employee_id=? AND comp_off_date=? AND status='APPROVED' LIMIT 1",
        (employee_id, work_date),
    ).fetchone()
    if comp:
        return "Approved comp-off"
    return None


def _streak_if_worked(conn, run_id: int, employee_id: int, work_date: str) -> int:
    """Consecutive calendar days worked if employee is assigned on work_date."""
    rows = conn.execute(
        """SELECT DISTINCT work_date FROM roster_assignments
           WHERE roster_run_id=? AND employee_id=? AND status='ASSIGNED' AND work_date<>?""",
        (run_id, employee_id, work_date),
    ).fetchall()
    days = {date.fromisoformat(r["work_date"]) for r in rows}
    days.add(date.fromisoformat(work_date))
    target = date.fromisoformat(work_date)
    left = right = target
    while left - timedelta(days=1) in days:
        left -= timedelta(days=1)
    while right + timedelta(days=1) in days:
        right += timedelta(days=1)
    return (right - left).days + 1


def _candidate_status(conn, run_id: int, employee_id: int, bp_id: int, work_date: str,
                      current_assignment_id: int | None = None, backup_only: bool = False) -> tuple[bool, str]:
    employee = conn.execute("SELECT active FROM employees WHERE id=?", (employee_id,)).fetchone()
    if not employee or not employee["active"]:
        return False, "Employee is inactive or missing"
    allowed_types = ("BACKUP",) if backup_only else ("PRIMARY", "BACKUP")
    marks = ",".join("?" for _ in allowed_types)
    eligible = conn.execute(
        f"""SELECT 1 FROM assignments WHERE employee_id=? AND brand_process_id=?
            AND active=1 AND assignment_type IN ({marks}) LIMIT 1""",
        (employee_id, bp_id, *allowed_types),
    ).fetchone()
    if not eligible:
        return False, "Employee is not an active eligible resource for this process"
    reason = _unavailable(conn, employee_id, work_date)
    if reason:
        return False, reason
    conflict = conn.execute(
        """SELECT 1
           FROM roster_assignments ra
           JOIN brand_processes assigned_bp ON assigned_bp.id=ra.brand_process_id
           JOIN brand_processes target_bp ON target_bp.id=?
           WHERE ra.roster_run_id=? AND ra.work_date=? AND ra.employee_id=?
             AND ra.status='ASSIGNED' AND ra.id<>COALESCE(?, -1)
             AND (ra.brand_process_id=target_bp.id OR assigned_bp.brand_id<>target_bp.brand_id)
           LIMIT 1""",
        (bp_id, run_id, work_date, employee_id, current_assignment_id),
    ).fetchone()
    if conflict:
        return False, "Already assigned to this process or another brand on this date"
    if _streak_if_worked(conn, run_id, employee_id, work_date) > _max_days(conn, employee_id):
        return False, "Would exceed maximum consecutive working days"
    return True, "Available"


def preview_employee_absence(roster_run_id: int, employee_id: int, work_date: str) -> pd.DataFrame:
    """Show affected assignments and backup candidates for a simulated absence."""
    date.fromisoformat(work_date)  # strict ISO date validation
    results = []
    with get_connection() as conn:
        affected = conn.execute(
            """SELECT ra.id AS roster_assignment_id, ra.brand_process_id, b.name AS brand,
                      pr.name AS process, ra.slot_number
               FROM roster_assignments ra
               JOIN brand_processes bp ON bp.id=ra.brand_process_id
               JOIN brands b ON b.id=bp.brand_id JOIN processes pr ON pr.id=bp.process_id
               WHERE ra.roster_run_id=? AND ra.work_date=? AND ra.employee_id=? AND ra.status='ASSIGNED'
               ORDER BY b.name,pr.name,ra.slot_number""",
            (roster_run_id, work_date, employee_id),
        ).fetchall()
        for slot in affected:
            candidates = conn.execute(
                """SELECT e.id,e.employee_code,e.full_name,p.name AS pod
                   FROM assignments a JOIN employees e ON e.id=a.employee_id
                   LEFT JOIN pods p ON p.id=e.pod_id
                   WHERE a.brand_process_id=? AND a.active=1 AND a.assignment_type='BACKUP' AND e.active=1
                   ORDER BY e.employee_code""",
                (slot["brand_process_id"],),
            ).fetchall()
            if not candidates:
                results.append({"roster_assignment_id":slot["roster_assignment_id"],"brand":slot["brand"],
                    "process":slot["process"],"slot":slot["slot_number"],"backup_employee":"—",
                    "employee_id":None,"pod":"—","eligible":False,"reason":"No backup configured"})
            for candidate in candidates:
                ok, reason = _candidate_status(conn, roster_run_id, candidate["id"],
                    slot["brand_process_id"], work_date, slot["roster_assignment_id"], backup_only=True)
                results.append({"roster_assignment_id":slot["roster_assignment_id"],"brand":slot["brand"],
                    "process":slot["process"],"slot":slot["slot_number"],
                    "backup_employee":f'{candidate["employee_code"]} · {candidate["full_name"]}',
                    "employee_id":candidate["id"],"pod":candidate["pod"] or "—",
                    "eligible":ok,"reason":reason})
    return pd.DataFrame(results, columns=["roster_assignment_id","brand","process","slot",
        "backup_employee","employee_id","pod","eligible","reason"])


def apply_backup_substitution(roster_run_id: int, roster_assignment_id: int, new_employee_id: int) -> None:
    with get_connection() as conn:
        row = conn.execute(
            """SELECT brand_process_id,work_date,employee_id,status FROM roster_assignments
               WHERE id=? AND roster_run_id=?""", (roster_assignment_id, roster_run_id)
        ).fetchone()
        if not row:
            raise ValueError("Roster slot was not found in the selected run.")
        if row["status"] != "ASSIGNED":
            raise ValueError("Only an assigned slot can be replaced.")
        ok, reason = _candidate_status(conn, roster_run_id, new_employee_id,
            row["brand_process_id"], row["work_date"], roster_assignment_id, backup_only=True)
        if not ok:
            raise ValueError(f"Backup substitution blocked: {reason}.")
        conn.execute(
            """UPDATE roster_assignments SET employee_id=?,status='ASSIGNED',
               reason='Changed through backup substitution' WHERE id=? AND roster_run_id=?""",
            (new_employee_id, roster_assignment_id, roster_run_id),
        )


def edit_roster_slot(roster_run_id: int, roster_assignment_id: int, new_employee_id: int) -> None:
    """Manual reassignment, restricted to active primary/backup resources and availability."""
    with get_connection() as conn:
        row = conn.execute(
            """SELECT brand_process_id,work_date,status FROM roster_assignments
               WHERE id=? AND roster_run_id=?""", (roster_assignment_id, roster_run_id)
        ).fetchone()
        if not row:
            raise ValueError("Roster slot was not found in the selected run.")
        ok, reason = _candidate_status(conn, roster_run_id, new_employee_id,
            row["brand_process_id"], row["work_date"], roster_assignment_id, backup_only=False)
        if not ok:
            raise ValueError(f"Manual edit blocked: {reason}.")
        conn.execute(
            """UPDATE roster_assignments SET employee_id=?,status='ASSIGNED',
               reason='Manually edited; constraints rechecked' WHERE id=? AND roster_run_id=?""",
            (new_employee_id, roster_assignment_id, roster_run_id),
        )


def get_resource_fragility() -> pd.DataFrame:
    """Summarize primary/backup pool size and single-point-of-failure exposure."""
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT bp.id AS brand_process_id,b.name AS brand,pr.name AS process,
                      bp.minimum_staff,
                      COUNT(DISTINCT CASE WHEN a.assignment_type='PRIMARY' AND a.active=1 AND e.active=1 THEN e.id END) AS primary_count,
                      COUNT(DISTINCT CASE WHEN a.assignment_type='BACKUP' AND a.active=1 AND e.active=1 THEN e.id END) AS backup_count
               FROM brand_processes bp JOIN brands b ON b.id=bp.brand_id
               JOIN processes pr ON pr.id=bp.process_id
               LEFT JOIN assignments a ON a.brand_process_id=bp.id
               LEFT JOIN employees e ON e.id=a.employee_id
               GROUP BY bp.id,b.name,pr.name,bp.minimum_staff ORDER BY b.name,pr.name"""
        ).fetchall()
    output=[]
    for r in rows:
        primary=int(r["primary_count"]); backup=int(r["backup_count"]); required=int(r["minimum_staff"])
        if primary < required:
            risk="Critical — primary capacity below minimum"
        elif backup == 0:
            risk="High — no backup resource"
        elif primary + backup < required + 1:
            risk="Medium — limited reserve capacity"
        else:
            risk="Lower — reserve resource configured"
        output.append({"brand":r["brand"],"process":r["process"],"minimum_staff":required,
            "primary_resources":primary,"backup_resources":backup,"risk":risk})
    return pd.DataFrame(output,columns=["brand","process","minimum_staff","primary_resources","backup_resources","risk"])
