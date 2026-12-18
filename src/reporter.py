from pathlib import Path
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.models import (
    AspiceFinding,
    AssigneeTicketRow,
    QualityGateSummary,
    TicketAnalysis,
)

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)

VERDICT_FILLS = {
    "GO": PatternFill("solid", fgColor="C6EFCE"),
    "CONDITIONAL GO": PatternFill("solid", fgColor="FFEB9C"),
    "NO-GO": PatternFill("solid", fgColor="FFC7CE"),
}

SEVERITY_FILLS = {
    "ERROR": PatternFill("solid", fgColor="FFC7CE"),
    "WARNING": PatternFill("solid", fgColor="FFEB9C"),
}


def populate_excel_report(
    template_path: str | Path,
    output_path: str | Path,
    scope_label: str,
    summary: QualityGateSummary,
    analyses: list[TicketAnalysis],
    findings: list[AspiceFinding],
) -> Path:
    """Populate the pre-styled Excel template with computed KPI and ASPICE data."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = load_workbook(template_path)

    # --- Sheet 1: Executive Summary ---
    ws = wb["Executive Summary"]
    ws["B2"] = scope_label

    values = [
        summary.verdict,
        summary.total_inflow,
        summary.fixed_with_gerrit,
        summary.rejected_status,
        summary.rejected_reassigned,
        summary.open_count,
        summary.open_critical_count,
        f"{summary.reject_rate_pct:.1f}%",
        f"{summary.traceability_coverage_pct:.1f}%",
        summary.error_count,
        summary.warning_count,
    ]
    for idx, val in enumerate(values, start=4):
        cell = ws.cell(row=idx, column=2, value=val)
        cell.alignment = Alignment(horizontal="center")

    verdict_cell = ws["B4"]
    verdict_cell.font = Font(bold=True, size=12)
    verdict_cell.fill = VERDICT_FILLS.get(summary.verdict)

    # --- Sheet 2: ASPICE Findings ---
    ws_findings = wb["ASPICE Findings"]
    for row_idx, f in enumerate(findings, start=2):
        ws_findings.cell(row=row_idx, column=1, value=f.issue_key)
        ws_findings.cell(row=row_idx, column=2, value=f.process_area)
        sev_cell = ws_findings.cell(row=row_idx, column=3, value=f.severity)
        sev_cell.fill = SEVERITY_FILLS.get(f.severity)
        sev_cell.alignment = Alignment(horizontal="center")
        ws_findings.cell(row=row_idx, column=4, value=f.rule_id)
        ws_findings.cell(row=row_idx, column=5, value=f.message)

    ws_findings.auto_filter.ref = f"A1:E{max(1, len(findings) + 1)}"

    # --- Sheet 3: Defect Data ---
    ws_data = wb["Defect Data"]
    for row_idx, a in enumerate(analyses, start=2):
        ws_data.cell(row=row_idx, column=1, value=a.issue_key)
        ws_data.cell(row=row_idx, column=2, value=a.summary)
        ws_data.cell(row=row_idx, column=3, value=a.priority_group)
        ws_data.cell(row=row_idx, column=4, value=", ".join(a.domain_labels))
        ws_data.cell(row=row_idx, column=5, value=a.current_status)
        ws_data.cell(row=row_idx, column=6, value=a.current_assignee or "")
        ws_data.cell(row=row_idx, column=7, value=", ".join(a.fix_versions))
        ws_data.cell(
            row=row_idx,
            column=8,
            value=a.inflow_date.isoformat() if a.inflow_date else "",
        )
        ws_data.cell(row=row_idx, column=9, value=a.outcome)
        ws_data.cell(
            row=row_idx,
            column=10,
            value=a.outcome_date.isoformat() if a.outcome_date else "",
        )
        ws_data.cell(row=row_idx, column=11, value=a.gerrit_link or "")

    ws_data.auto_filter.ref = f"A1:K{max(1, len(analyses) + 1)}"

    wb.save(out)
    return out


def generate_assignee_report(
    output_path: str | Path,
    assignee: str,
    period_label: str,
    rows: list[AssigneeTicketRow],
) -> Path:
    """Create a standalone Excel report for tickets handled by a specific assignee."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Assignee Report"

    ws["A1"] = f"Assignee Ticket Report: {assignee}"
    ws["A1"].font = Font(size=14, bold=True)
    ws.merge_cells("A1:H1")

    ws["A2"] = f"Period: {period_label} | Total tickets: {len(rows)}"
    ws["A2"].font = Font(italic=True)
    ws.merge_cells("A2:H2")

    headers = [
        "Issue ID",
        "Summary",
        "Labels",
        "Assigned Date",
        "Fixed Date (Gerrit)",
        "Rejected Date",
        "Outcome",
        "Gerrit Link",
    ]
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col_idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")

    for row_idx, r in enumerate(rows, start=5):
        ws.cell(row=row_idx, column=1, value=r.issue_key)
        ws.cell(row=row_idx, column=2, value=r.summary)
        ws.cell(row=row_idx, column=3, value=", ".join(r.labels))
        ws.cell(
            row=row_idx,
            column=4,
            value=r.assigned_date.isoformat() if r.assigned_date else "",
        )
        ws.cell(
            row=row_idx,
            column=5,
            value=r.fixed_date.isoformat() if r.fixed_date else "",
        )
        ws.cell(
            row=row_idx,
            column=6,
            value=r.rejected_date.isoformat() if r.rejected_date else "",
        )
        ws.cell(row=row_idx, column=7, value=r.outcome)
        ws.cell(row=row_idx, column=8, value=r.gerrit_link or "")

    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:H{max(4, len(rows) + 4)}"

    widths = [13, 44, 24, 15, 19, 15, 22, 40]
    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    wb.save(out)
    return out