import argparse
import json
from datetime import date
from pathlib import Path

from src.analyzer import analyze_issues
from src.models import JiraIssue, TeamConfig, TicketAnalysis
from src.reporter import populate_excel_report
from src.rules import build_quality_gate_summary, evaluate_aspice_findings


def load_config(path: str | Path) -> TeamConfig:
    """Load team and Jira mapping configuration from JSON."""
    with open(path, mode="r", encoding="utf-8") as f:
        return TeamConfig.model_validate(json.load(f))


def load_issues_json(path: str | Path) -> list[JiraIssue]:
    """Load Jira issues with changelog from a local JSON file."""
    with open(path, mode="r", encoding="utf-8") as f:
        raw_list = json.load(f)
    return [JiraIssue.model_validate(item) for item in raw_list]


def filter_by_mode(
    analyses: list[TicketAnalysis],
    mode: str,
    start_date: date | None,
    end_date: date | None,
    release: str | None,
) -> tuple[list[TicketAnalysis], str]:
    """Filter analyzed tickets according to the requested reporting mode."""
    if mode == "sprint":
        if not start_date or not end_date:
            raise ValueError("Sprint mode requires both --start and --end dates.")
        filtered = [
            a
            for a in analyses
            if (a.inflow_date and start_date <= a.inflow_date <= end_date)
            or (a.outcome_date and start_date <= a.outcome_date <= end_date)
        ]
        return filtered, f"Sprint ({start_date.isoformat()} to {end_date.isoformat()})"

    if mode == "release":
        if not release:
            raise ValueError("Release mode requires --release (e.g. R2.4).")
        filtered = [
            a
            for a in analyses
            if release in a.fix_versions and a.outcome == "Fixed (Gerrit)"
        ]
        return filtered, f"Release {release} — Fixed Defects (with Gerrit)"

    return analyses, "Total Project Summary (All Time)"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Template-driven ASPICE & Defect KPI Reporter for Jira"
    )
    parser.add_argument(
        "--mode",
        choices=["sprint", "release", "total"],
        default="total",
        help="Reporting mode: sprint, release, or total project summary.",
    )
    parser.add_argument("--start", type=date.fromisoformat, help="Sprint start YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="Sprint end YYYY-MM-DD")
    parser.add_argument("--release", help="Fix Version name for release mode (e.g. R2.4)")
    parser.add_argument("--config", default="config/team_config.json")
    parser.add_argument("--input", default="data/sample_jira_changelog.json")
    parser.add_argument("--template", default="templates/report_template.xlsx")
    parser.add_argument("--output", default="reports/aspice_qa_report.xlsx")
    args = parser.parse_args()

    config = load_config(args.config)
    issues = load_issues_json(args.input)
    all_analyses = analyze_issues(issues, config)

    filtered_analyses, scope_label = filter_by_mode(
        all_analyses, args.mode, args.start, args.end, args.release
    )
    findings = evaluate_aspice_findings(issues, filtered_analyses, config)
    summary = build_quality_gate_summary(issues, filtered_analyses, findings)

    out_path = populate_excel_report(
        template_path=args.template,
        output_path=args.output,
        scope_label=scope_label,
        summary=summary,
        analyses=filtered_analyses,
        findings=findings,
    )

    print(f"Scope: {scope_label}")
    print(
        f"Verdict: {summary.verdict} | Inflow: {summary.total_inflow} | "
        f"Fixed (Gerrit): {summary.fixed_with_gerrit} | "
        f"Rejected (Status): {summary.rejected_status} | "
        f"Rejected (Reassigned): {summary.rejected_reassigned} | "
        f"Reject Rate: {summary.reject_rate_pct:.1f}%"
    )
    print(f"Report saved to: {out_path}")


if __name__ == "__main__":
    main()