from datetime import date
from typing import Optional

from src.models import (
    AspiceFinding,
    JiraIssue,
    QualityGateSummary,
    TeamConfig,
    TicketAnalysis,
)


def evaluate_aspice_findings(
    issues: list[JiraIssue],
    analyses: list[TicketAnalysis],
    config: TeamConfig,
    reference_date: Optional[date] = None,
) -> list[AspiceFinding]:
    """Evaluate team-owned defects against ASPICE SUP.9 and SWE.6 rules."""
    ref_date = reference_date or date.today()
    issue_map = {i.issue_key: i for i in issues}
    fixed_statuses = {s.lower() for s in config.statuses.fixed}
    stale_limit = config.aspice_thresholds.stale_days_critical
    findings: list[AspiceFinding] = []

    for analysis in analyses:
        issue = issue_map.get(analysis.issue_key)
        if not issue:
            continue

        is_critical = analysis.priority_group == "Critical"

        # --- ASPICE SUP.9: Problem Resolution Management ---
        if analysis.outcome == "Open" and is_critical:
            if not issue.root_cause:
                findings.append(
                    AspiceFinding(
                        issue_key=issue.issue_key,
                        process_area="SUP.9",
                        severity="ERROR",
                        rule_id="SUP9-001",
                        message="Open Critical defect is missing Root Cause analysis.",
                    )
                )

            if analysis.inflow_date:
                age_days = (ref_date - analysis.inflow_date).days
                if age_days > stale_limit:
                    findings.append(
                        AspiceFinding(
                            issue_key=issue.issue_key,
                            process_area="SUP.9",
                            severity="ERROR",
                            rule_id="SUP9-002",
                            message=(
                                f"Open Critical defect is stale "
                                f"({age_days} days > {stale_limit}d threshold)."
                            ),
                        )
                    )

        # Fixed status without a valid Gerrit link is NOT accepted as fixed
        if (
            issue.status.strip().lower() in fixed_statuses
            and not issue.gerrit_link
            and analysis.outcome != "Rejected (Reassigned)"
        ):
            findings.append(
                AspiceFinding(
                    issue_key=issue.issue_key,
                    process_area="SUP.9",
                    severity="WARNING",
                    rule_id="SUP9-GERRIT-MISSING",
                    message=(
                        f"Ticket is in status '{issue.status}' without a Gerrit link; "
                        "excluded from Fixed KPI."
                    ),
                )
            )

        # --- ASPICE SWE.6: Bidirectional Traceability ---
        if is_critical and analysis.outcome in {"Open", "Fixed (Gerrit)"}:
            missing_links = []
            if not issue.linked_test_case:
                missing_links.append("Linked Test Case")
            if not issue.linked_requirement:
                missing_links.append("Linked Requirement")

            if missing_links:
                findings.append(
                    AspiceFinding(
                        issue_key=issue.issue_key,
                        process_area="SWE.6",
                        severity="ERROR",
                        rule_id="SWE6-001",
                        message=(
                            f"Critical defect is missing traceability links: "
                            f"{', '.join(missing_links)}."
                        ),
                    )
                )

    return findings


def build_quality_gate_summary(
    issues: list[JiraIssue],
    analyses: list[TicketAnalysis],
    findings: list[AspiceFinding],
) -> QualityGateSummary:
    """Compute aggregated KPI metrics and GO / CONDITIONAL GO / NO-GO verdict."""
    issue_map = {i.issue_key: i for i in issues}

    total_inflow = len(analyses)
    fixed_with_gerrit = sum(1 for a in analyses if a.outcome == "Fixed (Gerrit)")
    rejected_status = sum(1 for a in analyses if a.outcome == "Rejected (Status)")
    rejected_reassigned = sum(
        1 for a in analyses if a.outcome == "Rejected (Reassigned)"
    )
    open_count = sum(1 for a in analyses if a.outcome == "Open")
    open_critical_count = sum(
        1 for a in analyses if a.outcome == "Open" and a.priority_group == "Critical"
    )

    total_rejected = rejected_status + rejected_reassigned
    completed_total = fixed_with_gerrit + total_rejected
    reject_rate_pct = (
        round((total_rejected / completed_total) * 100, 1)
        if completed_total > 0
        else 0.0
    )

    # Traceability coverage over Critical defects owned by our team (Open or Fixed)
    traced_scope = [
        a
        for a in analyses
        if a.priority_group == "Critical" and a.outcome in {"Open", "Fixed (Gerrit)"}
    ]
    traced_ok = 0
    for a in traced_scope:
        issue = issue_map.get(a.issue_key)
        if issue and issue.linked_test_case and issue.linked_requirement:
            traced_ok += 1

    traceability_pct = (
        round((traced_ok / len(traced_scope)) * 100, 1) if traced_scope else 100.0
    )

    error_count = sum(1 for f in findings if f.severity == "ERROR")
    warning_count = sum(1 for f in findings if f.severity == "WARNING")

    if error_count > 0:
        verdict = "NO-GO"
    elif warning_count > 0:
        verdict = "CONDITIONAL GO"
    else:
        verdict = "GO"

    return QualityGateSummary(
        verdict=verdict,
        total_inflow=total_inflow,
        fixed_with_gerrit=fixed_with_gerrit,
        rejected_status=rejected_status,
        rejected_reassigned=rejected_reassigned,
        open_count=open_count,
        open_critical_count=open_critical_count,
        reject_rate_pct=reject_rate_pct,
        traceability_coverage_pct=traceability_pct,
        error_count=error_count,
        warning_count=warning_count,
    )