# Deployment and submission checklist

## Deploy on Streamlit Community Cloud

1. Create a GitHub repository and push the contents of this folder (the `app.py` file must be at the repository root).
2. Open https://share.streamlit.io/ and sign in with GitHub.
3. Choose **Create app**, select the repository and branch, and set the main file path to `app.py`.
4. Deploy. Streamlit Cloud installs packages from `requirements.txt`.
5. Open the deployed URL and test Dashboard, Daily Demand, Roster Generator, Roster Views, Availability and Change Management.
6. Keep the GitHub repository public if the assessment requires public source access. Do not commit real employee personal data or secrets.

## Important persistence note
The demo uses SQLite at `data/roster.db`. A hosted demo may use an ephemeral filesystem, and a redeploy/restart can reset local data. The app seeds the illustrative dataset when the employee table is empty. For durable multi-user production use, migrate to a managed PostgreSQL database and configure secrets through the hosting platform.

## Submission items to fill in
- Public app URL: **[paste deployed Streamlit URL]**
- GitHub repository: **[paste public repository URL]**
- Demo video (3–5 minutes): **[paste video URL]**
- LinkedIn profile: **[paste profile URL]**
- Approach note: `APPROACH.md`
- README: `README.md`

## Suggested 3–5 minute demo flow
1. Dashboard and sample workforce overview (20–30 sec).
2. Daily Demand: show operating calendars and minimum staffing (35–45 sec).
3. Roster Generator: generate a month and explain assigned versus unfilled slots (45–60 sec).
4. Independent validation and CSV export (30–40 sec).
5. Roster Views: switch between company, pod, brand, process and employee (35–45 sec).
6. Availability: add an approved leave/comp-off and explain that regeneration consumes it (30–40 sec).
7. Change Management: simulate absence, show backup eligibility, apply a safe substitution, and show resource fragility (45–60 sec).
8. Close with limitations and next steps (15–20 sec).
