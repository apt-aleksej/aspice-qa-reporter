# ASPICE & Defect KPI Reporter (Jira)

![Tests](https://github.com/apt-aleksej/aspice-qa-reporter/actions/workflows/tests.yml/badge.svg)

A template-driven Python reporting tool designed for **automotive and multi-vendor Jira projects**. It parses Jira changelog history to compute accurate team-level defect KPIs, evaluates **Automotive SPICE (SUP.9 & SWE.6)** quality gates, and populates a pre-styled **Excel (`.xlsx`)** template for sprint, release, and full-project management reporting.

## Why This Approach?

In large multi-vendor automotive programs, multiple suppliers share a single Jira project. Naive status/created-date counts distort team KPIs. This tool models real-world Defect Management rules:

- **Changelog-based Inflow:** A defect counts as **Inflow** only from the date it is assigned to a member of the monitored team (`config/team_config.json`).
- **Gerrit-verified Fixes:** A defect is counted as **Fixed** only if a valid **Gerrit link** is attached. Closed/Resolved tickets without a Gerrit link are flagged under ASPICE SUP.9 (`SUP9-GERRIT-MISSING`).
- **Split Reject Tracking:**
  - **Rejected (Status):** Transitioned to a `Rejected` status while owned by the team.
  - **Rejected (Reassigned):** Reassigned away from the team to an external vendor/team.
- **Label-based Domain Prioritization:** System priority is collapsed into `Critical` vs. `Other`; granular domain/priority metadata is extracted from Jira labels (e.g., `domain:bt`, `domain:ota`, `prio:high`).
- **Template-Driven Excel Output:** Styling, formulas, and the **Reject Rate Pie Chart** live inside `templates/report_template.xlsx`. Python only populates data, allowing fast layout changes for stakeholders without modifying code.

## Automotive SPICE Alignment

This tool automates basic compliance checks aligned with **Automotive SPICE® (VDA QMC)**:

- **[SUP.9 – Problem Resolution Management](https://www.automotivespice.com/):**
  - Verifies that open `Critical` defects have documented root-cause analysis (`SUP9-001`) and do not exceed the staleness threshold (`SUP9-002`).
  - Flags tickets moved to a fixed status without an attached Gerrit change link (`SUP9-GERRIT-MISSING`).
- **[SWE.6 – Software Qualification Test](https://www.automotivespice.com/):**
  - Checks bidirectional traceability links (`Linked Test Case` and `Linked Requirement`) for `Critical` defects (`SWE6-001`) and reports overall Traceability Coverage (%).

<img width="1919" height="1035" alt="image" src="https://github.com/user-attachments/assets/567355da-bf65-4626-be05-0ff2b08be523" />

<img width="1920" height="1030" alt="image" src="https://github.com/user-attachments/assets/81a073f2-e3c2-439f-95ac-098405cc07a9" />

<img width="1912" height="1082" alt="image" src="https://github.com/user-attachments/assets/b0ebd45a-5ce2-4bff-9783-89b02fcac0c0" />

<img width="1918" height="1025" alt="image" src="https://github.com/user-attachments/assets/cfbd3505-f226-4fa3-876f-1cad5256df3a" />


## Quick Start

```bash
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt

# 1. Generate the reusable Excel template (one-off)
python scripts/create_template.py

# 2. Run any of the 3 reporting modes
python -m src.cli --mode total --output reports/total_summary.xlsx
python -m src.cli --mode sprint --start 2026-12-01 --end 2026-12-14 --output reports/sprint_report.xlsx
python -m src.cli --mode release --release R2.4 --output reports/release_R2.4.xlsx
<<<<<<< HEAD
=======
python -m src.cli --mode assignee --assignee m.schmidt --start 2026-11-01 --end 2026-12-31 --output reports/m_schmidt_report.xlsx
>>>>>>> 328a0c7 (Add per-assignee ticket report mode with changelog dates)
