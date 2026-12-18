from pathlib import Path
from openpyxl import Workbook
from openpyxl.chart import PieChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def create_template(output_path: str | Path = "templates/report_template.xlsx") -> Path:
    """Create a reusable Excel report template with pre-built layout and Pie Chart."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()

    # --- Sheet 1: Executive Summary ---
    ws = wb.active
    ws.title = "Executive Summary"

    ws["A1"] = "ASPICE & Defect KPI Report"
    ws["A1"].font = Font(size=15, bold=True)
    ws.merge_cells("A1:D1")

    ws["A2"] = "Mode / Scope:"
    ws["A2"].font = Font(bold=True)
    ws.merge_cells("B2:D2")

    summary_labels = [
        "Quality Gate Verdict",
        "Total Inflow (Team)",
        "Fixed (with Gerrit)",
        "Rejected (Status)",
        "Rejected (Reassigned)",
        "Open Defects",
        "Open Critical Defects",
        "Reject Rate (%)",
        "Traceability Coverage (%)",
        "ASPICE Errors (Blocking)",
        "ASPICE Warnings",
    ]
    for idx, label in enumerate(summary_labels, start=4):
        cell = ws.cell(row=idx, column=1, value=label)
        cell.font = Font(bold=True)
        ws.cell(row=idx, column=2).alignment = Alignment(horizontal="center")

    # Small source table for the Reject Rate Pie Chart (rows 17..20)
    ws["A17"] = "Outcome Category"
    ws["B17"] = "Count"
    for col in (1, 2):
        c = ws.cell(row=17, column=col)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = Alignment(horizontal="center")

    pie_rows = [
        ("Fixed (Gerrit)", "=B6"),
        ("Rejected (Status)", "=B7"),
        ("Rejected (Reassigned)", "=B8"),
    ]
    for offset, (label, formula) in enumerate(pie_rows, start=18):
        ws.cell(row=offset, column=1, value=label)
        ws.cell(row=offset, column=2, value=formula).alignment = Alignment(
            horizontal="center"
        )

    pie = PieChart()
    pie.title = "Outcome Breakdown (Reject Rate)"
    data_ref = Reference(ws, min_col=2, min_row=17, max_row=20)
    labels_ref = Reference(ws, min_col=1, min_row=18, max_row=20)
    pie.add_data(data_ref, titles_from_data=True)
    pie.set_categories(labels_ref)
    pie.width = 14
    pie.height = 9
    ws.add_chart(pie, "D4")

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 18

    # --- Sheet 2: ASPICE Findings ---
    ws_findings = wb.create_sheet(title="ASPICE Findings")
    findings_headers = [
        "Issue Key",
        "Process Area",
        "Severity",
        "Rule ID",
        "Finding Description",
    ]
    for col_idx, header in enumerate(findings_headers, start=1):
        cell = ws_findings.cell(row=1, column=col_idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
    ws_findings.freeze_panes = "A2"
    for col_idx, width in enumerate([14, 15, 12, 20, 62], start=1):
        ws_findings.column_dimensions[get_column_letter(col_idx)].width = width

    # --- Sheet 3: Defect Data ---
    ws_data = wb.create_sheet(title="Defect Data")
    data_headers = [
        "Issue Key",
        "Summary",
        "Priority Group",
        "Domain Labels",
        "Current Status",
        "Assignee",
        "Fix Versions",
        "Inflow Date",
        "Outcome",
        "Outcome Date",
        "Gerrit Link",
    ]
    for col_idx, header in enumerate(data_headers, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
    ws_data.freeze_panes = "A2"
    data_widths = [13, 40, 14, 24, 15, 15, 14, 13, 21, 13, 38]
    for col_idx, width in enumerate(data_widths, start=1):
        ws_data.column_dimensions[get_column_letter(col_idx)].width = width

    wb.save(out)
    return out


if __name__ == "__main__":
    path = create_template()
    print(f"Template created at: {path}")