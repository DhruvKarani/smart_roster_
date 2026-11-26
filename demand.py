from calendar import monthrange
from datetime import date
import pandas as pd
from database import fetch_all

RULE_LABELS = {
    "EVERY_DAY": "365-day operations",
    "EXCLUDE_PUBLIC_HOLIDAYS": "Public holidays off",
    "EXCLUDE_SUNDAYS": "Sundays off",
    "EXCLUDE_SUNDAYS_AND_PUBLIC_HOLIDAYS": "Sundays and public holidays off",
}

def is_operating(day: date, rule: str, holiday_dates: set[date]) -> bool:
    if rule in ("EXCLUDE_SUNDAYS", "EXCLUDE_SUNDAYS_AND_PUBLIC_HOLIDAYS") and day.weekday() == 6:
        return False
    if rule in ("EXCLUDE_PUBLIC_HOLIDAYS", "EXCLUDE_SUNDAYS_AND_PUBLIC_HOLIDAYS") and day in holiday_dates:
        return False
    return True

def build_monthly_demand(year: int, month: int) -> pd.DataFrame:
    holiday_rows = fetch_all(
        "SELECT holiday_date, name, region FROM public_holidays WHERE substr(holiday_date,1,7)=?",
        (f"{year:04d}-{month:02d}",)
    )
    holiday_map = {date.fromisoformat(r["holiday_date"]): (r["name"], r["region"]) for r in holiday_rows}
    holiday_dates = set(holiday_map)
    requirements = fetch_all("""
        SELECT bp.id AS brand_process_id, b.name AS brand, pr.name AS process,
               bp.operating_rule, bp.minimum_staff
        FROM brand_processes bp
        JOIN brands b ON b.id=bp.brand_id
        JOIN processes pr ON pr.id=bp.process_id
        WHERE b.active=1 ORDER BY b.name, pr.name
    """)
    rows = []
    for req in requirements:
        for day_num in range(1, monthrange(year, month)[1] + 1):
            day = date(year, month, day_num)
            holiday = holiday_map.get(day)
            operating = is_operating(day, req["operating_rule"], holiday_dates)
            rows.append({
                "date": day.isoformat(), "day": day.strftime("%A"),
                "brand": req["brand"], "process": req["process"],
                "operating_rule": req["operating_rule"],
                "rule_description": RULE_LABELS.get(req["operating_rule"], req["operating_rule"]),
                "is_public_holiday": holiday is not None,
                "holiday_name": holiday[0] if holiday else "",
                "is_operating": operating,
                "required_staff": int(req["minimum_staff"]) if operating else 0,
                "brand_process_id": req["brand_process_id"],
            })
    return pd.DataFrame(rows)

def monthly_demand_summary(demand: pd.DataFrame) -> pd.DataFrame:
    if demand.empty:
        return pd.DataFrame(columns=["brand", "process", "operating_days", "total_staff_slots",
                                     "minimum_staff_per_day", "operating_rule"])
    result = demand.groupby(["brand", "process", "operating_rule"], as_index=False).agg(
        operating_days=("is_operating", "sum"),
        total_staff_slots=("required_staff", "sum"),
        minimum_staff_per_day=("required_staff", "max"),
    ).sort_values(["brand", "process"])
    result["operating_rule"] = result["operating_rule"].map(lambda x: RULE_LABELS.get(x, x))
    return result
