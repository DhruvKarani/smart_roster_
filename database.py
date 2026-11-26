import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "roster.db"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS pods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    lead_name TEXT NOT NULL,
    description TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_code TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    pod_id INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    joining_date TEXT,
    FOREIGN KEY (pod_id) REFERENCES pods(id)
);

CREATE TABLE IF NOT EXISTS brands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    industry TEXT DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
);

CREATE TABLE IF NOT EXISTS processes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT ''
);

-- A brand can configure a different operating rule and staffing demand for each process.
CREATE TABLE IF NOT EXISTS brand_processes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_id INTEGER NOT NULL,
    process_id INTEGER NOT NULL,
    operating_rule TEXT NOT NULL DEFAULT 'EVERY_DAY'
        CHECK(operating_rule IN (
            'EVERY_DAY',
            'EXCLUDE_PUBLIC_HOLIDAYS',
            'EXCLUDE_SUNDAYS',
            'EXCLUDE_SUNDAYS_AND_PUBLIC_HOLIDAYS'
        )),
    minimum_staff INTEGER NOT NULL DEFAULT 1 CHECK(minimum_staff >= 1),
    notes TEXT DEFAULT '',
    UNIQUE(brand_id, process_id),
    FOREIGN KEY (brand_id) REFERENCES brands(id) ON DELETE CASCADE,
    FOREIGN KEY (process_id) REFERENCES processes(id)
);

-- An assignment connects an employee to a specific brand-process requirement.
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    brand_process_id INTEGER NOT NULL,
    assignment_type TEXT NOT NULL DEFAULT 'PRIMARY'
        CHECK(assignment_type IN ('PRIMARY', 'BACKUP')),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    UNIQUE(employee_id, brand_process_id),
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE,
    FOREIGN KEY (brand_process_id) REFERENCES brand_processes(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS public_holidays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    holiday_date TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    region TEXT DEFAULT 'India'
);

CREATE TABLE IF NOT EXISTS leaves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK(status IN ('PENDING', 'APPROVED', 'REJECTED')),
    reason TEXT DEFAULT '',
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS comp_offs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    comp_off_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'APPROVED'
        CHECK(status IN ('PENDING', 'APPROVED', 'REJECTED')),
    notes TEXT DEFAULT '',
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS employee_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    preferred_weekly_off TEXT DEFAULT '',
    max_consecutive_days INTEGER DEFAULT 6,
    notes TEXT DEFAULT '',
    UNIQUE(employee_id),
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
);
"""

def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with get_connection() as conn:
        conn.executescript(SCHEMA)

def fetch_all(query, params=()):
    with get_connection() as conn:
        return conn.execute(query, params).fetchall()

def execute(query, params=()):
    with get_connection() as conn:
        cur = conn.execute(query, params)
        return cur.lastrowid

def table_counts():
    tables = ["pods", "employees", "brands", "processes", "brand_processes",
              "assignments", "public_holidays", "leaves", "comp_offs"]
    with get_connection() as conn:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
