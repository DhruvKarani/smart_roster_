"""Shared query helpers for scoped roster views."""
import pandas as pd
from database import get_connection


def roster_view_data(roster_run_id: int, scope: str = "Company", value: str | None = None) -> pd.DataFrame:
    clauses = ["ra.roster_run_id = ?"]
    params = [int(roster_run_id)]
    scope_map = {
        "Pod": "p.name = ?",
        "Brand": "b.name = ?",
        "Process": "pr.name = ?",
        "Employee": "e.employee_code = ?",
    }
    if scope in scope_map:
        clauses.append(scope_map[scope])
        params.append(value)
    sql = f"""
        SELECT ra.work_date AS date, e.employee_code, e.full_name AS employee,
               p.name AS pod, b.name AS brand, pr.name AS process,
               ra.slot_number, ra.status, ra.reason
        FROM roster_assignments ra
        JOIN brand_processes bp ON bp.id=ra.brand_process_id
        JOIN brands b ON b.id=bp.brand_id
        JOIN processes pr ON pr.id=bp.process_id
        LEFT JOIN employees e ON e.id=ra.employee_id
        LEFT JOIN pods p ON p.id=e.pod_id
        WHERE {' AND '.join(clauses)}
        ORDER BY ra.work_date,b.name,pr.name,ra.slot_number
    """
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)
