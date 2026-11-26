# SmartRoster — Technical Approach Note

## 1. Problem and solution
SmartRoster is a browser-based roster planning MVP for multi-brand operations. It models employees, pods, brands, processes, resource assignments, working calendars and employee availability, then creates a monthly roster while retaining every unmet staffing requirement as an explicit unfilled slot.

## 2. Architecture and technology
The application uses Streamlit for the web interface, Python/Pandas for demand and roster logic, and SQLite for relational persistence. The code is separated into `database.py` (schema and persistence), `demand.py` (calendar expansion), `roster.py` (allocation and independent validation), `change_management.py` (safe substitutions and impact checks), and `phase5_views.py` (scoped roster queries). This keeps UI code separate from the core scheduling rules.

## 3. Data model
Pods contain employees. Brands and processes are connected through `brand_processes`, where each pair stores its operating calendar and minimum daily staffing. `assignments` links employees to a brand-process as PRIMARY or BACKUP. Separate tables hold public holidays, leave, comp-offs and employee preferences. Generated runs and slot-level assignments are persisted separately so a roster can be reviewed and changed after generation.

## 4. Demand calculation
For every month, each configured brand-process pair is expanded into daily rows. The operating rule determines whether a date contributes staffing demand: every day, excluding public holidays, excluding Sundays, or excluding both Sundays and public holidays. Demand is computed independently of employee availability so staffing shortages remain visible rather than being hidden by the allocator.

## 5. Allocation strategy and constraints
The allocator processes dates in order and prioritizes the brand-process slots with the fewest eligible primary resources. Eligible employees are considered using workload balance, consecutive-day streak and preferred weekly-off penalty. Approved leave, approved comp-off, maximum consecutive working days, inactive status and cross-brand same-day allocation conflicts are hard constraints. A single-resource employee may cover multiple processes for the same brand on a day, consistent with the sample model. If no eligible person exists, the slot is stored as UNFILLED with a reason.

## 6. Validation and change handling
Validation re-checks demand coverage and employee constraints after generation. Change Management can preview an employee absence, inspect configured backups, apply a backup substitution, or manually reassign a slot. A candidate must be active, assigned to the relevant process, available, not allocated to a conflicting slot and within the consecutive-day limit. Resource fragility highlights processes with insufficient primary capacity or no backup pool.

## 7. Views and exports
Roster Views provides company-wide and filtered pod, brand, process and employee views. Demand, roster and resource-risk data can be exported as CSV. Availability screens allow leave, comp-off and weekly-off preferences to be recorded before a roster is generated or regenerated.

## 8. Assumptions, limitations and future improvements
The sample dataset is illustrative, not a representation of a real employer's workforce. Preferred weekly off is a soft preference; the current allocator does not guarantee exactly one weekly off in every seven-day window. The MVP uses a deterministic greedy heuristic rather than a mathematical optimization solver, so it aims for feasible and balanced assignments but does not claim a globally optimal roster. The database is SQLite and is suitable for a small demonstration; a multi-user production deployment should use PostgreSQL, authentication, role-based permissions, audit logs, backups and transactional concurrency controls. Holiday records must be configured for the relevant operating region. The system does not yet model shift start/end times, skills, overtime, fairness across weekends, employee availability windows or labor-law rules beyond the configured consecutive-day cap.

## Suggested next iteration
Move persistence to PostgreSQL, introduce authentication and role permissions, add shift-level demand and skill matrices, and replace the greedy allocator with OR-Tools CP-SAT for hard/soft constraint optimization. Add audit history for every manual edit and a publish/approval workflow.
