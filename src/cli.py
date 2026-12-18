import argparse
import json
from datetime import date
from pathlib import Path

from src.analyzer import analyze_for_assignee, analyze_issues
from src.jira_client import fetch_jira_issues
from src.models import JiraIssue, TeamConfig, TicketAnalysis
from src.reporter import generate_assignee_report, populate_excel_report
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
        "--source",
        choices=["json", "jira"],
        default="json",
        help="Data source: local JSON file or live Jira REST API.",
    )
    parser.add_argument(
        "--jql",
        default="project = AUTO ORDER BY created DESC",
        help="JQL query used when --source jira is selected.",
    )
    parser.add_argument(
        "--mode",
        choices=["sprint", "release", "total", "assignee"],
        default="total",
        help="Reporting mode: sprint, release, total, or assignee.",
    )
    parser.add_argument(
        "--assignee",
        help="Target assignee username for assignee mode (e.g. m.schmidt).",
    )
    parser.add_argument("--start", type=date.fromisoformat, help="Start date YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="End date YYYY-MM-DD")
    parser.add_argument("--release", help="Fix Version name for release mode (e.g. R2.4)")
    parser.add_argument("--config", default="config/team_config.json")
    parser.add_argument("--input", default="data/sample_jira_changelog.json")
    parser.add_argument("--template", default="templates/report_template.xlsx")
    parser.add_argument("--output", default="reports/aspice_qa_report.xlsx")
    args = parser.parse_args()

    config = load_config(args.config)

    if args.source == "jira":
        issues = fetch_jira_issues(jql=args.jql, config=config)
    else:
        issues = load_issues_json(args.input)

    if args.mode == "assignee":
        if not args.assignee:
            raise ValueError("Assignee mode requires --assignee (e.g. m.schmidt).")
        rows = analyze_for_assignee(
            issues, config, args.assignee, args.start, args.end
        )
        period_label = (
            f"{args.start.isoformat()} to {args.end.isoformat()}"
            if args.start and args.end
            else "All Time"
        )
        out_path = generate_assignee_report(
            output_path=args.output,
            assignee=args.assignee,
            period_label=period_label,
            rows=rows,
        )
        print(
            f"Assignee: {args.assignee} | Period: {period_label} | Tickets: {len(rows)}"
        )
        print(f"Report saved to: {out_path}")
        return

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