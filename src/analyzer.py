from datetime import date
from typing import Optional

from src.models import JiraIssue, TeamConfig, TicketAnalysis


def _normalize_user(user: Optional[str]) -> str:
    """Normalize Jira assignee identifiers for case-insensitive matching."""
    return (user or "").strip().lower()


def _is_team_member(user: Optional[str], team_set: set[str]) -> bool:
    """Return True if the given user belongs to the monitored team."""
    return _normalize_user(user) in team_set


def _extract_domain_labels(labels: list[str], prefixes: list[str]) -> list[str]:
    """Filter Jira labels matching configured domain/priority prefixes."""
    if not prefixes:
        return list(labels)
    lower_prefixes = tuple(p.lower() for p in prefixes)
    return [lbl for lbl in labels if lbl.lower().startswith(lower_prefixes)]


def _map_priority(raw_priority: str, config: TeamConfig) -> str:
    """Collapse Jira system priority into 'Critical' or 'Other'."""
    critical_set = {p.lower() for p in config.priority_mapping.critical_values}
    return "Critical" if raw_priority.strip().lower() in critical_set else "Other"


def analyze_issue(issue: JiraIssue, config: TeamConfig) -> TicketAnalysis:
    """Analyze a single Jira issue using changelog history relative to our team.

    Business rules:
      - Inflow: First date the issue was assigned to any member in team_members.
      - Fixed (Gerrit): Issue reached a fixed status AND has a valid Gerrit link.
      - Rejected (Status): Issue transitioned to a rejected status while on our team.
      - Rejected (Reassigned): Issue was reassigned from our team to an external user.
      - External: Issue was never assigned to our team (excluded from team KPIs).
    """
    team_set = {_normalize_user(m) for m in config.team_members}
    fixed_statuses = {s.lower() for s in config.statuses.fixed}
    rejected_statuses = {s.lower() for s in config.statuses.rejected}

    sorted_history = sorted(issue.changelog, key=lambda h: h.created)

    inflow_date: Optional[date] = None
    outcome = "External"
    outcome_date: Optional[date] = None
    currently_on_team = False

    # Walk changelog chronologically to track team ownership and transitions
    for entry in sorted_history:
        for item in entry.items:
            field_name = item.field.strip().lower()

            if field_name == "assignee":
                to_team = _is_team_member(item.to_string, team_set)
                from_team = _is_team_member(item.from_string, team_set)

                if to_team:
                    if inflow_date is None:
                        inflow_date = entry.created
                    currently_on_team = True
                elif from_team or currently_on_team:
                    # Reassigned away from our team to an external team/vendor
                    currently_on_team = False
                    outcome = "Rejected (Reassigned)"
                    outcome_date = entry.created

            elif field_name == "status" and currently_on_team:
                new_status = (item.to_string or "").strip().lower()
                if new_status in rejected_statuses:
                    outcome = "Rejected (Status)"
                    outcome_date = entry.created
                elif new_status in fixed_statuses and issue.gerrit_link:
                    outcome = "Fixed (Gerrit)"
                    outcome_date = entry.created

    # Fallback: if current assignee is on our team but changelog didn't record the assignment
    if inflow_date is None and _is_team_member(issue.assignee, team_set):
        inflow_date = issue.created
        currently_on_team = True

    if inflow_date is not None and outcome == "External":
        current_status_lower = issue.status.strip().lower()
        if current_status_lower in rejected_statuses:
            outcome = "Rejected (Status)"
            outcome_date = outcome_date or issue.updated
        elif current_status_lower in fixed_statuses and issue.gerrit_link:
            outcome = "Fixed (Gerrit)"
            outcome_date = outcome_date or issue.updated
        else:
            outcome = "Open"

    return TicketAnalysis(
        issue_key=issue.issue_key,
        summary=issue.summary,
        priority_group=_map_priority(issue.priority_raw, config),
        domain_labels=_extract_domain_labels(
            issue.labels, config.domain_label_prefixes
        ),
        current_status=issue.status,
        current_assignee=issue.assignee,
        fix_versions=list(issue.fix_versions),
        gerrit_link=issue.gerrit_link,
        inflow_date=inflow_date,
        outcome=outcome,
        outcome_date=outcome_date,
    )


def analyze_issues(
    issues: list[JiraIssue], config: TeamConfig
) -> list[TicketAnalysis]:
    """Analyze a batch of Jira issues and exclude strictly external tickets."""
    results = [analyze_issue(issue, config) for issue in issues]
    return [r for r in results if r.outcome != "External"]