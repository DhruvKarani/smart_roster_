import streamlit as st
import pandas as pd
from database import init_db, fetch_all, execute, table_counts
from seed import seed
from demand import build_monthly_demand, monthly_demand_summary
from roster import generate_monthly_roster, validate_roster, get_roster, list_roster_runs
from change_management import preview_employee_absence, apply_backup_substitution, edit_roster_slot, get_resource_fragility
from phase5_views import roster_view_data

st.set_page_config(page_title="SmartRoster", page_icon="📅", layout="wide")

init_db()
if not fetch_all("SELECT id FROM employees LIMIT 1"):
    seed()

st.title("📅 SmartRoster")
st.caption("Roster management workspace · Phases 1–4: setup, demand, roster generation and change management")

pages = ["Dashboard", "Daily Demand", "Roster Generator", "Roster Views", "Change Management", "Availability", "Employees", "Brands", "Assignments", "Pods & Processes"]
page = st.sidebar.radio("Navigation", pages)

def dataframe(query, params=()):
    rows = fetch_all(query, params)
    return pd.DataFrame([dict(r) for r in rows])

if page == "Dashboard":
    st.subheader("Operations overview")
    counts = table_counts()
    cols = st.columns(4)
    for col, label, key in zip(cols, ["Employees", "Brands", "Pods", "Processes"],
                               ["employees", "brands", "pods", "processes"]):
        col.metric(label, counts[key])
    cols = st.columns(3)
    for col, label, key in zip(cols, ["Brand-process rules", "Assignments", "Public holidays"],
                               ["brand_processes", "assignments", "public_holidays"]):
        col.metric(label, counts[key])

    st.markdown("### Staffing pattern")
    summary = dataframe("""
        SELECT b.name AS brand,
               COUNT(DISTINCT CASE WHEN a.assignment_type='PRIMARY' AND a.active=1
                                   THEN a.employee_id END) AS primary_employees,
               COUNT(DISTINCT bp.id) AS processes
        FROM brands b
        LEFT JOIN brand_processes bp ON bp.brand_id=b.id
        LEFT JOIN assignments a ON a.brand_process_id=bp.id
        GROUP BY b.id ORDER BY b.name
    """)
    if not summary.empty:
        st.dataframe(summary, use_container_width=True, hide_index=True)
    st.info("SmartRoster supports demand planning, monthly roster generation, independent validation and controlled roster changes.")


elif page == "Daily Demand":
    st.subheader("Monthly operational demand")
    st.caption("Demand follows each brand-process calendar, independently of employee availability.")
    c1, c2 = st.columns(2)
    year = c1.selectbox("Year", [2026, 2027, 2028], index=0)
    month = c2.selectbox("Month", list(range(1, 13)), index=11,
        format_func=lambda m: pd.Timestamp(year=year, month=m, day=1).strftime("%B"))
    demand = build_monthly_demand(int(year), int(month))
    if demand.empty:
        st.warning("No brand-process requirements configured. Add them under Assignments.")
    else:
        a, b, c = st.columns(3)
        a.metric("Configured brand-processes", demand[["brand", "process"]].drop_duplicates().shape[0])
        b.metric("Operating demand days", int(demand["is_operating"].sum()))
        c.metric("Total staffing slots", int(demand["required_staff"].sum()))
        st.markdown("### Requirement summary")
        st.dataframe(monthly_demand_summary(demand), use_container_width=True, hide_index=True)
        brands = ["All brands"] + sorted(demand["brand"].unique().tolist())
        chosen = st.selectbox("Filter brand", brands)
        view = demand if chosen == "All brands" else demand[demand["brand"] == chosen]
        if not st.checkbox("Show non-operating dates too", value=False):
            view = view[view["is_operating"]]
        cols = ["date", "day", "brand", "process", "rule_description", "is_public_holiday",
                "holiday_name", "is_operating", "required_staff"]
        st.dataframe(view[cols].rename(columns={
            "date":"Date", "day":"Day", "brand":"Brand", "process":"Process",
            "rule_description":"Operating rule", "is_public_holiday":"Public holiday",
            "holiday_name":"Holiday name", "is_operating":"Operating?",
            "required_staff":"Required staff"
        }), use_container_width=True, hide_index=True)
        st.download_button("Download full monthly demand CSV",
            data=demand.to_csv(index=False).encode("utf-8"),
            file_name=f"monthly_demand_{year}_{month:02d}.csv", mime="text/csv")

elif page == "Roster Generator":
    st.subheader("Monthly roster generator")
    st.caption("Only active PRIMARY assignments are eligible for automatic allocation. BACKUP assignments are reserved for a later change-management phase.")
    c1, c2 = st.columns(2)
    roster_year = c1.selectbox("Roster year", [2026, 2027, 2028], index=0, key="roster_year")
    roster_month = c2.selectbox("Roster month", list(range(1, 13)), index=11,
        format_func=lambda m: pd.Timestamp(year=roster_year, month=m, day=1).strftime("%B"), key="roster_month")
    st.warning("Generating the same month again replaces its previous generated roster.")
    if st.button("Generate / Regenerate monthly roster", type="primary"):
        try:
            run_id = generate_monthly_roster(int(roster_year), int(roster_month))
            st.session_state["active_roster_run"] = run_id
            st.success(f"Roster generated successfully (Run #{run_id}).")
        except Exception as exc:
            st.error(f"Roster generation failed: {exc}")

    runs = list_roster_runs()
    if not runs.empty:
        options = {f"{int(r.year)}-{int(r.month):02d} · Run #{int(r.id)}": int(r.id) for r in runs.itertuples()}
        default_run = st.session_state.get("active_roster_run", int(runs.iloc[0]["id"]))
        labels = list(options)
        default_index = next((i for i, label in enumerate(labels) if options[label] == default_run), 0)
        selected_label = st.selectbox("View generated roster", labels, index=default_index)
        selected_run = options[selected_label]
        roster_df = get_roster(selected_run)
        if not roster_df.empty:
            assigned = int((roster_df["status"] == "ASSIGNED").sum())
            unfilled = int((roster_df["status"] == "UNFILLED").sum())
            a, b, c = st.columns(3)
            a.metric("Assigned slots", assigned)
            b.metric("Unfilled slots", unfilled)
            c.metric("Total demand slots", len(roster_df))
            st.markdown("### Generated assignments")
            st.dataframe(roster_df, use_container_width=True, hide_index=True)
            st.download_button("Download roster CSV", roster_df.to_csv(index=False).encode("utf-8"),
                file_name=f"roster_run_{selected_run}.csv", mime="text/csv")
        st.markdown("### Independent validation")
        validation = validate_roster(selected_run)
        errors = int((validation["severity"] == "ERROR").sum())
        if errors:
            st.error(f"Validation found {errors} issue(s). Review the report below.")
        else:
            st.success("Validation passed: no rule violations detected.")
        st.dataframe(validation, use_container_width=True, hide_index=True)
    else:
        st.info("No roster has been generated yet. Select a month and generate the first roster.")

elif page == "Roster Views":
    st.subheader("Roster views")
    st.caption("View the generated roster at company, pod, brand, process or employee level.")
    runs = list_roster_runs()
    if runs.empty:
        st.info("Generate a roster first under Roster Generator.")
    else:
        run_options = {f"{int(r.year)}-{int(r.month):02d} · Run #{int(r.id)}": int(r.id) for r in runs.itertuples()}
        run_label = st.selectbox("Roster run", list(run_options), key="views_run")
        run_id = run_options[run_label]
        scope = st.radio("View level", ["Company", "Pod", "Brand", "Process", "Employee"], horizontal=True, key="view_scope")
        filter_value = None
        if scope == "Pod":
            opts = [r["name"] for r in fetch_all("SELECT name FROM pods ORDER BY name")]
            filter_value = st.selectbox("Pod", opts, key="view_pod") if opts else None
        elif scope == "Brand":
            opts = [r["name"] for r in fetch_all("SELECT name FROM brands ORDER BY name")]
            filter_value = st.selectbox("Brand", opts, key="view_brand") if opts else None
        elif scope == "Process":
            opts = [r["name"] for r in fetch_all("SELECT name FROM processes ORDER BY name")]
            filter_value = st.selectbox("Process", opts, key="view_process") if opts else None
        elif scope == "Employee":
            opts = [f'{r["employee_code"]} · {r["full_name"]}' for r in fetch_all("SELECT employee_code,full_name FROM employees ORDER BY employee_code")]
            chosen = st.selectbox("Employee", opts, key="view_employee") if opts else None
            filter_value = chosen.split(" · ")[0] if chosen else None
        view = roster_view_data(run_id, scope, filter_value)
        if not view.empty:
            total = len(view)
            assigned = int((view["status"] == "ASSIGNED").sum())
            unfilled = int((view["status"] == "UNFILLED").sum())
            a, b, c = st.columns(3)
            a.metric("Slots", total)
            b.metric("Assigned", assigned)
            c.metric("Unfilled", unfilled)
            status_filter = st.selectbox("Status filter", ["All", "ASSIGNED", "UNFILLED"], key="view_status")
            if status_filter != "All":
                view = view[view["status"] == status_filter]
            st.dataframe(view, use_container_width=True, hide_index=True)
            st.download_button("Download this view as CSV", view.to_csv(index=False).encode("utf-8"),
                file_name=f"roster_{scope.lower()}_run_{run_id}.csv", mime="text/csv")
        else:
            st.info("No roster rows match this view.")

elif page == "Availability":
    st.subheader("Employee availability and calendar")
    st.caption("Maintain approved leave, comp-offs and preferred weekly-off settings before generating or regenerating a roster.")
    employee_rows = fetch_all("SELECT id,employee_code,full_name FROM employees ORDER BY employee_code")
    employee_options = {f'{r["employee_code"]} · {r["full_name"]}': int(r["id"]) for r in employee_rows}
    if not employee_options:
        st.info("Add employees first.")
    else:
        with st.expander("＋ Record leave", expanded=False):
            with st.form("availability_leave_form"):
                who = st.selectbox("Employee", list(employee_options), key="leave_employee")
                c1, c2 = st.columns(2)
                leave_start = c1.date_input("Start date", key="leave_start")
                leave_end = c2.date_input("End date", key="leave_end")
                leave_status = st.selectbox("Status", ["PENDING", "APPROVED", "REJECTED"], key="leave_status")
                leave_reason = st.text_input("Reason (optional)")
                save_leave = st.form_submit_button("Save leave")
                if save_leave:
                    if leave_end < leave_start:
                        st.error("End date must be on or after start date.")
                    else:
                        execute("INSERT INTO leaves(employee_id,start_date,end_date,status,reason) VALUES(?,?,?,?,?)",
                            (employee_options[who], leave_start.isoformat(), leave_end.isoformat(), leave_status, leave_reason.strip()))
                        st.success("Leave record saved.")
                        st.rerun()
        with st.expander("＋ Record comp-off", expanded=False):
            with st.form("availability_comp_form"):
                who_comp = st.selectbox("Employee", list(employee_options), key="comp_employee")
                comp_date = st.date_input("Comp-off date", key="comp_date")
                comp_status = st.selectbox("Status", ["PENDING", "APPROVED", "REJECTED"], index=1, key="comp_status")
                comp_notes = st.text_input("Notes (optional)")
                save_comp = st.form_submit_button("Save comp-off")
                if save_comp:
                    execute("INSERT INTO comp_offs(employee_id,comp_off_date,status,notes) VALUES(?,?,?,?)",
                        (employee_options[who_comp], comp_date.isoformat(), comp_status, comp_notes.strip()))
                    st.success("Comp-off record saved.")
                    st.rerun()
        with st.expander("＋ Update weekly-off preference", expanded=False):
            with st.form("availability_pref_form"):
                who_pref = st.selectbox("Employee", list(employee_options), key="pref_employee")
                preferred = st.selectbox("Preferred weekly off", ["None", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
                max_days = st.number_input("Maximum consecutive working days", min_value=1, max_value=14, value=6)
                save_pref = st.form_submit_button("Save preference")
                if save_pref:
                    emp_id = employee_options[who_pref]
                    day_value = "" if preferred == "None" else preferred
                    execute("""INSERT INTO employee_preferences(employee_id,preferred_weekly_off,max_consecutive_days)
                        VALUES(?,?,?) ON CONFLICT(employee_id) DO UPDATE SET
                        preferred_weekly_off=excluded.preferred_weekly_off,
                        max_consecutive_days=excluded.max_consecutive_days""", (emp_id, day_value, int(max_days)))
                    st.success("Employee preference updated.")
                    st.rerun()
    st.markdown("### Leave records")
    leave_df = dataframe("""SELECT e.employee_code,e.full_name,l.start_date,l.end_date,l.status,l.reason
        FROM leaves l JOIN employees e ON e.id=l.employee_id ORDER BY l.start_date DESC""")
    st.dataframe(leave_df, use_container_width=True, hide_index=True)
    st.markdown("### Comp-off records")
    comp_df = dataframe("""SELECT e.employee_code,e.full_name,c.comp_off_date,c.status,c.notes
        FROM comp_offs c JOIN employees e ON e.id=c.employee_id ORDER BY c.comp_off_date DESC""")
    st.dataframe(comp_df, use_container_width=True, hide_index=True)
    st.markdown("### Public holidays")
    holidays = dataframe("SELECT holiday_date,name,region FROM public_holidays ORDER BY holiday_date")
    st.dataframe(holidays, use_container_width=True, hide_index=True)

elif page == "Change Management":
    st.subheader("Roster changes and resource resilience")
    runs = list_roster_runs()
    if runs.empty:
        st.info("Generate a monthly roster before using change management.")
    else:
        run_options = {f"{int(r.year)}-{int(r.month):02d} · Run #{int(r.id)}": int(r.id) for r in runs.itertuples()}
        run_label = st.selectbox("Roster run", list(run_options), key="change_run")
        run_id = run_options[run_label]
        roster_dates = [r["work_date"] for r in fetch_all(
            "SELECT DISTINCT work_date FROM roster_assignments WHERE roster_run_id=? ORDER BY work_date", (run_id,))]
        roster_date = st.selectbox("Date to review", roster_dates, key="change_date") if roster_dates else None
        employees = fetch_all("SELECT id,employee_code,full_name FROM employees WHERE active=1 ORDER BY employee_code")
        employee_labels = {f'{r["employee_code"]} · {r["full_name"]}': int(r["id"]) for r in employees}

        if roster_date and employee_labels:
            st.markdown("### Simulate an employee absence")
            absent_label = st.selectbox("Employee unavailable", list(employee_labels), key="absence_employee")
            if st.button("Analyze impact and find backups", key="analyze_absence"):
                selected_absent_id = employee_labels[absent_label]
                st.session_state["absence_preview"] = {
                    "run_id": run_id, "employee_id": selected_absent_id, "date": roster_date,
                    "data": preview_employee_absence(run_id, selected_absent_id, roster_date)
                }
            preview_state = st.session_state.get("absence_preview")
            preview = None
            if preview_state and preview_state.get("run_id") == run_id and preview_state.get("employee_id") == employee_labels[absent_label] and preview_state.get("date") == roster_date:
                preview = preview_state["data"]
            if preview is not None:
                if preview.empty:
                    st.info("This employee has no assigned slots on the selected date.")
                else:
                    st.dataframe(preview.drop(columns=["employee_id"]), use_container_width=True, hide_index=True)
                    valid = preview[preview["eligible"] == True]
                    if not valid.empty:
                        choice_labels = {
                            f'{r["brand"]} / {r["process"]} · {r["backup_employee"]} (slot #{int(r["roster_assignment_id"])})':
                            (int(r["roster_assignment_id"]), int(r["employee_id"]))
                            for r in valid.to_dict("records")
                        }
                        chosen_change = st.selectbox("Apply backup replacement", list(choice_labels), key="backup_choice")
                        if st.button("Apply selected backup", type="primary", key="apply_backup"):
                            try:
                                slot_id, replacement_id = choice_labels[chosen_change]
                                apply_backup_substitution(run_id, slot_id, replacement_id)
                                st.success("Backup substitution applied. Re-run validation in Roster Generator.")
                                st.session_state.pop("absence_preview", None)
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

        st.divider()
        st.markdown("### Manual roster edit")
        slots = fetch_all("""SELECT ra.id,ra.work_date,ra.status,ra.employee_id,b.name AS brand,
            pr.name AS process,ra.slot_number,COALESCE(e.employee_code,'UNFILLED') AS employee_code,
            COALESCE(e.full_name,'Unfilled') AS employee_name,ra.brand_process_id
            FROM roster_assignments ra JOIN brand_processes bp ON bp.id=ra.brand_process_id
            JOIN brands b ON b.id=bp.brand_id JOIN processes pr ON pr.id=bp.process_id
            LEFT JOIN employees e ON e.id=ra.employee_id
            WHERE ra.roster_run_id=? ORDER BY ra.work_date,b.name,pr.name,ra.slot_number""", (run_id,))
        if slots:
            slot_labels = {f'{r["work_date"]} · {r["brand"]} / {r["process"]} · slot {r["slot_number"]} · {r["employee_code"]}': r for r in slots}
            chosen_slot_label = st.selectbox("Roster slot", list(slot_labels), key="manual_slot")
            chosen_slot = slot_labels[chosen_slot_label]
            eligible_rows = fetch_all("""SELECT e.id,e.employee_code,e.full_name,a.assignment_type
                FROM assignments a JOIN employees e ON e.id=a.employee_id
                WHERE a.brand_process_id=? AND a.active=1 AND e.active=1
                ORDER BY CASE a.assignment_type WHEN 'PRIMARY' THEN 0 ELSE 1 END,e.employee_code""",
                (chosen_slot["brand_process_id"],))
            eligible_labels = {f'{r["employee_code"]} · {r["full_name"]} ({r["assignment_type"]})': int(r["id"]) for r in eligible_rows}
            if eligible_labels:
                new_emp_label = st.selectbox("Reassign to", list(eligible_labels), key="manual_employee")
                if st.button("Save manual edit", key="save_manual_edit"):
                    try:
                        edit_roster_slot(run_id, int(chosen_slot["id"]), eligible_labels[new_emp_label])
                        st.success("Roster slot updated. Constraints were checked before saving.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
            else:
                st.warning("No active primary or backup resource is configured for this process.")

    st.divider()
    st.markdown("### Resource fragility analysis")
    fragility = get_resource_fragility()
    if fragility.empty:
        st.info("No brand-process resources configured yet.")
    else:
        st.dataframe(fragility, use_container_width=True, hide_index=True)
        st.download_button("Download resource risk report", fragility.to_csv(index=False).encode("utf-8"),
            file_name="resource_fragility_report.csv", mime="text/csv")

elif page == "Employees":
    st.subheader("Employee directory")
    with st.expander("＋ Add employee", expanded=False):
        with st.form("add_employee"):
            c1, c2 = st.columns(2)
            code = c1.text_input("Employee code", placeholder="E036")
            name = c2.text_input("Full name")
            email = c1.text_input("Email")
            pods = fetch_all("SELECT id, name FROM pods ORDER BY name")
            pod_map = {p["name"]: p["id"] for p in pods}
            pod_name = c2.selectbox("Pod", list(pod_map))
            submitted = st.form_submit_button("Add employee")
            if submitted:
                if not code.strip() or not name.strip() or not email.strip():
                    st.error("Employee code, name and email are required.")
                else:
                    try:
                        execute("""INSERT INTO employees(employee_code,full_name,email,pod_id)
                                   VALUES(?,?,?,?)""",
                                (code.strip(), name.strip(), email.strip(), pod_map[pod_name]))
                        st.success(f"Added {name}.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Could not add employee: {e}")

    df = dataframe("""
        SELECT e.employee_code, e.full_name, e.email, p.name AS pod,
               CASE WHEN e.active=1 THEN 'Active' ELSE 'Inactive' END AS status
        FROM employees e JOIN pods p ON p.id=e.pod_id
        ORDER BY e.employee_code
    """)
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption(f"{len(df)} employees")

elif page == "Brands":
    st.subheader("Brand directory")
    with st.expander("＋ Add brand", expanded=False):
        with st.form("add_brand"):
            brand_name = st.text_input("Brand name")
            industry = st.text_input("Industry / category")
            submitted = st.form_submit_button("Add brand")
            if submitted:
                if not brand_name.strip():
                    st.error("Brand name is required.")
                else:
                    try:
                        execute("INSERT INTO brands(name,industry) VALUES(?,?)",
                                (brand_name.strip(), industry.strip()))
                        st.success(f"Added {brand_name}.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Could not add brand: {e}")

    df = dataframe("""
        SELECT b.name AS brand, b.industry,
               COUNT(DISTINCT bp.id) AS processes,
               COUNT(DISTINCT CASE WHEN a.assignment_type='PRIMARY' AND a.active=1
                                   THEN a.employee_id END) AS primary_employees
        FROM brands b
        LEFT JOIN brand_processes bp ON bp.brand_id=b.id
        LEFT JOIN assignments a ON a.brand_process_id=bp.id
        GROUP BY b.id ORDER BY b.name
    """)
    st.dataframe(df, use_container_width=True, hide_index=True)

elif page == "Assignments":
    st.subheader("Brand / process / employee assignments")
    with st.expander("＋ Add process requirement and assign employee", expanded=False):
        brands = fetch_all("SELECT id,name FROM brands ORDER BY name")
        processes = fetch_all("SELECT id,name FROM processes ORDER BY name")
        employees = fetch_all("SELECT id,employee_code,full_name FROM employees WHERE active=1 ORDER BY employee_code")
        with st.form("add_assignment"):
            c1, c2 = st.columns(2)
            brand_map = {x["name"]: x["id"] for x in brands}
            process_map = {x["name"]: x["id"] for x in processes}
            employee_map = {f'{x["employee_code"]} · {x["full_name"]}': x["id"] for x in employees}
            brand = c1.selectbox("Brand", list(brand_map))
            process = c2.selectbox("Process", list(process_map))
            employee = c1.selectbox("Employee", list(employee_map))
            rule = c2.selectbox("Operating rule", [
                "EVERY_DAY", "EXCLUDE_PUBLIC_HOLIDAYS", "EXCLUDE_SUNDAYS",
                "EXCLUDE_SUNDAYS_AND_PUBLIC_HOLIDAYS"
            ])
            minimum = c1.number_input("Minimum staff per operating day", min_value=1, max_value=20, value=1)
            assignment_type = c2.selectbox("Assignment type", ["PRIMARY", "BACKUP"])
            submitted = st.form_submit_button("Save assignment")
            if submitted:
                try:
                    row = fetch_all("SELECT id FROM brand_processes WHERE brand_id=? AND process_id=?",
                                    (brand_map[brand], process_map[process]))
                    if row:
                        bp_id = row[0]["id"]
                        execute("UPDATE brand_processes SET operating_rule=?,minimum_staff=? WHERE id=?",
                                (rule, int(minimum), bp_id))
                    else:
                        bp_id = execute("""INSERT INTO brand_processes
                            (brand_id,process_id,operating_rule,minimum_staff) VALUES(?,?,?,?)""",
                            (brand_map[brand], process_map[process], rule, int(minimum)))
                    execute("""INSERT INTO assignments(employee_id,brand_process_id,assignment_type)
                                VALUES(?,?,?)""",
                             (employee_map[employee], bp_id, assignment_type))
                    st.success("Assignment saved.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not save assignment: {e}")

    df = dataframe("""
        SELECT b.name AS brand, pr.name AS process, bp.operating_rule,
               bp.minimum_staff, e.employee_code, e.full_name,
               p.name AS pod, a.assignment_type
        FROM assignments a
        JOIN employees e ON e.id=a.employee_id
        JOIN pods p ON p.id=e.pod_id
        JOIN brand_processes bp ON bp.id=a.brand_process_id
        JOIN brands b ON b.id=bp.brand_id
        JOIN processes pr ON pr.id=bp.process_id
        WHERE a.active=1
        ORDER BY b.name, pr.name, e.employee_code
    """)
    st.dataframe(df, use_container_width=True, hide_index=True)

elif page == "Pods & Processes":
    st.subheader("Operational pods")
    pods = dataframe("SELECT name AS pod, lead_name AS pod_lead, description FROM pods ORDER BY name")
    st.dataframe(pods, use_container_width=True, hide_index=True)
    st.subheader("Available processes")
    processes = dataframe("SELECT name AS process, description FROM processes ORDER BY name")
    st.dataframe(processes, use_container_width=True, hide_index=True)

st.divider()
st.caption("SmartRoster · Complete MVP: master data, demand planning, roster generation, validation, scoped views and change management")
