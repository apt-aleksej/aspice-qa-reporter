from pathlib import Path
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from src.models import AspiceFinding, QualityGateSummary, TicketAnalysis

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