from database import get_connection, init_db

PODS = [
    ("Pod Alpha", "Aarav Mehta", "Customer experience operations"),
    ("Pod Bravo", "Isha Shah", "D2C support and conversions"),
    ("Pod Charlie", "Kabir Rao", "Retention and delivery operations"),
    ("Pod Delta", "Meera Nair", "Multi-brand operations"),
    ("Pod Echo", "Rohan Desai", "Customer support operations"),
]

PROCESSES = [
    ("Customer Support", "Customer queries, tickets and escalations"),
    ("Abandoned Cart Conversions", "Recover abandoned carts and convert leads"),
    ("Retention", "Repeat purchase and customer retention"),
    ("Non-Delivery Report", "NDR follow-up and delivery resolution"),
    ("Order Operations", "Order processing and operational coordination"),
    ("Social Support", "Customer support through social channels"),
]

# 25 brands: 20 single-resource brands (80%) and 5 multi-resource brands.
SINGLE_BRANDS = [
    ("NovaCare", "Healthcare & Wellness"),
    ("UrbanNest", "Home & Living"),
    ("PureGlow", "Beauty"),
    ("FitFuel", "Nutrition"),
    ("DailyDose", "Wellness"),
    ("PetCircle", "Pet Care"),
    ("TrendHive", "Fashion"),
    ("HomeAura", "Home & Living"),
    ("SkinTheory", "Skincare"),
    ("FreshKart", "Grocery"),
    ("LoomLane", "Fashion"),
    ("KitchenCraft", "Home & Kitchen"),
    ("MellowMats", "Lifestyle"),
    ("GlowBasket", "Beauty"),
    ("NutriRoot", "Nutrition"),
    ("Pawfect", "Pet Care"),
    ("TravelLite", "Travel Accessories"),
    ("ThePlantCo", "Lifestyle"),
    ("LittleSprout", "Baby & Kids"),
    ("DailyWear", "Fashion"),
]

MULTI_BRANDS = [
    ("LuxeLiving", "Premium Home & Living"),
    ("TechNova", "Consumer Electronics"),
    ("GreenBasket", "Grocery"),
    ("ActiveEdge", "Sports & Fitness"),
    ("VelvetSkin", "Beauty"),
]

FIRST_NAMES = [
    "Aarav","Vivaan","Aditya","Vihaan","Arjun","Reyansh","Ayaan",
    "Ishaan","Sai","Atharv","Aadhya","Ananya","Diya","Ira","Myra",
    "Saanvi","Anika","Kiara","Riya","Avni","Meera","Ishita","Sara",
    "Navya","Pari","Kabir","Rohan","Neel","Dev","Mira","Tara","Kian",
    "Zoya","Aditi","Yash"
]
LAST_NAMES = [
    "Shah","Mehta","Patel","Rao","Nair","Desai","Kulkarni",
    "Joshi","Iyer","Kapoor","Malhotra","Pillai","Menon","Khan",
    "Chopra","Saxena","Bose","Jain","Verma","Naidu"
]
POD_IDS = [1, 2, 3, 4, 5]

def seed():
    init_db()
    with get_connection() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        if existing:
            print("Database already contains data; seed skipped.")
            return

        conn.executemany(
            "INSERT INTO pods(name, lead_name, description) VALUES(?,?,?)", PODS
        )
        conn.executemany(
            "INSERT INTO processes(name, description) VALUES(?,?)", PROCESSES
        )
        conn.executemany(
            "INSERT INTO brands(name, industry) VALUES(?,?)",
            SINGLE_BRANDS + MULTI_BRANDS
        )

        # Create 35 employees across five operational pods.
        for i in range(35):
            first = FIRST_NAMES[i]
            last = LAST_NAMES[i % len(LAST_NAMES)]
            code = f"E{i+1:03d}"
            email = f"{first.lower()}.{last.lower()}{i+1}@example.com"
            pod_id = POD_IDS[i % len(POD_IDS)]
            conn.execute(
                """INSERT INTO employees
                   (employee_code, full_name, email, pod_id, joining_date)
                   VALUES(?,?,?,?,?)""",
                (code, f"{first} {last}", email, pod_id, "2025-06-01")
            )
            conn.execute(
                """INSERT INTO employee_preferences
                   (employee_id, preferred_weekly_off, max_consecutive_days)
                   VALUES(?,?,?)""",
                (i + 1, ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][i % 7], 6)
            )

        process_ids = {
            row["name"]: row["id"]
            for row in conn.execute("SELECT id, name FROM processes").fetchall()
        }
        brand_ids = {
            row["name"]: row["id"]
            for row in conn.execute("SELECT id, name FROM brands").fetchall()
        }

        # The 20 single-resource brands each have one employee assigned to all
        # processes configured for that brand.
        single_processes = [
            ["Customer Support", "Non-Delivery Report"],
            ["Customer Support", "Abandoned Cart Conversions"],
            ["Customer Support", "Retention"],
            ["Customer Support", "Non-Delivery Report", "Retention"],
            ["Customer Support"],
        ]
        for idx, (brand, _) in enumerate(SINGLE_BRANDS):
            employee_id = idx + 1
            selected = single_processes[idx % len(single_processes)]
            for proc in selected:
                rule = "EVERY_DAY" if brand == "NovaCare" and proc == "Customer Support" else (
                    "EXCLUDE_SUNDAYS_AND_PUBLIC_HOLIDAYS" if idx % 3 == 0 else
                    "EXCLUDE_PUBLIC_HOLIDAYS" if idx % 3 == 1 else "EVERY_DAY"
                )
                min_staff = 1
                cur = conn.execute(
                    """INSERT INTO brand_processes
                       (brand_id, process_id, operating_rule, minimum_staff, notes)
                       VALUES(?,?,?,?,?)""",
                    (brand_ids[brand], process_ids[proc], rule, min_staff,
                     "365-day coverage example" if brand == "NovaCare" and proc == "Customer Support" else "")
                )
                conn.execute(
                    "INSERT INTO assignments(employee_id, brand_process_id, assignment_type) VALUES(?,?,?)",
                    (employee_id, cur.lastrowid, "PRIMARY")
                )

        # Five brands with three employees each. Employees usually own separate
        # processes; TechNova demonstrates two employees sharing Customer Support.
        next_employee = 21
        multi_config = {
            "LuxeLiving": [("Customer Support", 1), ("Abandoned Cart Conversions", 1), ("Non-Delivery Report", 1)],
            "TechNova": [("Customer Support", 2), ("Non-Delivery Report", 1)],
            "GreenBasket": [("Customer Support", 1), ("Retention", 1), ("Order Operations", 1)],
            "ActiveEdge": [("Customer Support", 1), ("Abandoned Cart Conversions", 1), ("Retention", 1)],
            "VelvetSkin": [("Customer Support", 1), ("Retention", 1), ("Social Support", 1)],
        }
        for brand, _ in MULTI_BRANDS:
            employee_ids = [next_employee, next_employee + 1, next_employee + 2]
            next_employee += 3
            offset = 0
            for proc, required in multi_config[brand]:
                cur = conn.execute(
                    """INSERT INTO brand_processes
                       (brand_id, process_id, operating_rule, minimum_staff, notes)
                       VALUES(?,?,?,?,?)""",
                    (brand_ids[brand], process_ids[proc],
                     "EXCLUDE_SUNDAYS_AND_PUBLIC_HOLIDAYS" if brand != "TechNova" else "EXCLUDE_PUBLIC_HOLIDAYS",
                     required, "Shared-process coverage example" if required > 1 else "")
                )
                for _ in range(required):
                    conn.execute(
                        "INSERT INTO assignments(employee_id, brand_process_id, assignment_type) VALUES(?,?,?)",
                        (employee_ids[offset], cur.lastrowid, "PRIMARY")
                    )
                    offset += 1
            # Any unused third employee is assigned as a backup to the first process.
            if offset < 3:
                bp_id = conn.execute(
                    "SELECT id FROM brand_processes WHERE brand_id=? ORDER BY id LIMIT 1",
                    (brand_ids[brand],)
                ).fetchone()["id"]
                conn.execute(
                    "INSERT INTO assignments(employee_id, brand_process_id, assignment_type) VALUES(?,?,?)",
                    (employee_ids[2], bp_id, "BACKUP")
                )

        # Example public holidays for the demonstration month/year.
        conn.executemany(
            "INSERT INTO public_holidays(holiday_date, name, region) VALUES(?,?,?)",
            [
                ("2026-12-25", "Christmas Day", "India"),
                ("2026-12-31", "Year End Holiday", "Demo Region"),
                ("2027-01-26", "Republic Day", "India"),
            ]
        )

        print("Seed completed: 35 employees, 25 brands, 5 pods, 6 processes.")

if __name__ == "__main__":
    seed()
