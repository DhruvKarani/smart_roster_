# SmartRoster — Smart Roster Management System

A browser-based roster management application for multi-brand operations teams.

## Included in Phase 1

- SQLite database with relational tables for pods, employees, brands, processes, brand-process requirements, assignments, public holidays, leaves, comp-offs and employee preferences.
- 35 sample employees across 5 pods.
- 25 sample brands: 20 single-resource brands (80%) and 5 multi-resource brands.
- 6 operational processes.
- Configurable operating rules and minimum staffing per brand-process pair.
- Streamlit screens to browse employees, brands, pods, processes and assignments.
- UI forms to add employees, brands and assignments without modifying application code.

## Run locally

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python seed.py
streamlit run app.py
```

The database is created at `data/roster.db`. The app automatically initializes and seeds an empty database on first run.

## Sample data notes

- `NovaCare` has a Customer Support process configured for 365-day operations.
- Most single-resource brands have one employee assigned across all their configured processes.
- Multi-resource brands split work across process owners.
- `TechNova` demonstrates two employees assigned to the same Customer Support process.
- Public holiday examples are included for December 2026 and January 2027.
- Employee preferred weekly-off days are seeded as preferences; they are not hard constraints.

## Database model

- `pods` → one pod contains many employees.
- `employees` → employees belong to a pod.
- `brands` and `processes` → connected through `brand_processes`.
- `brand_processes` stores brand-specific operating calendars and minimum daily staffing.
- `assignments` connects employees to brand-process requirements, with PRIMARY or BACKUP type.
- `leaves`, `comp_offs`, `public_holidays`, and `employee_preferences` store availability inputs for roster planning.



## Phase 2: Daily demand engine

- `demand.py` expands each configured brand-process requirement into one row per calendar date.
- Supports 365-day operations, public holidays off, Sundays off, and Sundays plus public holidays off.
- Demand is independent of employee weekly offs, leave and comp-offs.
- The Daily Demand screen provides monthly summaries, brand filtering, daily demand and CSV export.

## Phase 3 — Monthly roster generation

Open **Roster Generator**, choose a year and month, and generate the roster. The allocator uses active `PRIMARY` employee-to-brand-process assignments, approved leave, approved comp-offs, preferred weekly-off day (as a preference), and each employee's maximum consecutive working-day setting. An employee can receive at most one slot per day. Demand that cannot be staffed is retained as an explicit `UNFILLED` slot rather than hidden.

The independent validation report checks demand coverage, duplicate same-day allocation, approved leave/comp-off conflicts, and maximum consecutive working days. Regenerating a month replaces that month's generated roster. `BACKUP` assignments are not automatically allocated in this phase.

## Phase 4 — Change management and resilience

Open **Change Management** after generating a roster:

- Simulate an employee absence on a selected roster date and see affected slots plus configured backup candidates.
- Apply a backup substitution only when the backup is active, assigned as a backup for that brand-process, not on approved leave/comp-off, not already rostered that date, and within the consecutive-day limit.
- Manually reassign a slot to an active primary or backup resource. The same availability and assignment checks run before the edit is saved.
- Review and export a resource-fragility report showing primary capacity, backup capacity, and a risk classification for each brand-process.

Changes are applied to the selected generated roster. Use **Roster Generator** to review the updated assignments and independent validation report. Absence simulation itself does not create a leave record or alter employee master data.

## Phase 5 — Roster views, availability and deployment

- **Roster Views** supports company-wide, pod, brand, process and employee-level filtering, with status filtering and CSV export.
- **Availability** supports leave and comp-off records (pending/approved/rejected), employee weekly-off preferences and maximum consecutive-day settings. Approved leave and comp-off are considered by the roster generator.
- `.streamlit/config.toml` provides deployment-friendly defaults. `DEPLOYMENT.md` explains Streamlit Community Cloud deployment, submission placeholders and a short demo sequence.
- `APPROACH.md` documents the architecture, data model, allocation logic, validation, assumptions, limitations and future improvements.

## Run locally

Python 3.10+ recommended. From the project root:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The database is created at `data/roster.db`. The app automatically initializes and seeds an empty database on first run. The sample dataset is illustrative. Do not enter real employee personal data into a public demo.

## Known limitations

This is an assessment MVP, not a production workforce-management platform. Preferred weekly off is a soft preference and is not a guaranteed weekly rest-day constraint. The deterministic greedy allocator is not a globally optimal solver. Shift times, skill matrices, overtime, weekend fairness, authentication, role-based access, audit history and persistent hosted database storage are not implemented. See `APPROACH.md` for details.

## Design Q&A (implementation summary)

**1. How is the application structured?**  
A Streamlit UI calls separate Python modules for database access, demand expansion, roster generation/validation, change management and scoped views. SQLite stores master data and generated roster runs.

**2. How are brands, processes and employees represented?**  
Employees belong to pods. Brands connect to processes through a brand-process requirement record containing an operating rule and minimum staffing. Employee assignments to that requirement are classified as PRIMARY or BACKUP.

**3. How is daily staffing demand calculated?**  
Each brand-process requirement is expanded across the selected month. Its configured operating calendar decides whether the date is operational; the minimum staff value becomes the number of required slots on operating dates.

**4. How does the roster generator choose employees?**  
It prioritizes the most constrained brand-process slots, then selects among eligible primary employees using preferred-off penalty, current workload and consecutive-day streak. The algorithm is deterministic for a stable dataset.

**5. How are conflicts and unavailable employees handled?**  
Inactive employees, approved leave, approved comp-offs, maximum consecutive-day limits and cross-brand same-day conflicts block assignment. Same-brand multi-process assignments are allowed by the sample operating assumption. Unfillable demand is retained as an UNFILLED slot.

**6. How is roster correctness checked?**  
A separate validation pass checks staffing coverage, same-day cross-brand allocation conflicts, approved leave/comp-off and consecutive-day limits. It reports issues rather than silently correcting the roster.

**7. What happens when an employee becomes unavailable after generation?**  
Change Management previews affected slots and checks configured backup resources. A backup substitution or manual edit is saved only after eligibility and availability checks. Resource fragility identifies process pools with weak primary or backup coverage.

**8. What are the key trade-offs and next steps?**  
The MVP favors transparent, deterministic behavior and explicit understaffing over a claim of optimal scheduling. SQLite and a greedy heuristic keep the demo simple. A production version should use PostgreSQL, authentication, audit history, richer shift/skill constraints and an optimization solver such as OR-Tools CP-SAT.

*These are concise implementation-oriented answers. If the assessment PDF specifies a different set of eight questions, use its exact wording when preparing the final submission response.*
