from datetime import date
from typing import Optional

from src.models import AssigneeTicketRow, JiraIssue, TeamConfig, TicketAnalysis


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


def analyze_for_assignee(
    issues: list[JiraIssue],
    config: TeamConfig,
    target_assignee: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> list[AssigneeTicketRow]:
    """Build per-ticket report for a specific assignee within an optional date range.

    Dates tracked strictly from changelog history:
      - assigned_date: when the ticket was assigned to target_assignee.
      - fixed_date: when a Gerrit reference was attached while owned by target_assignee.
      - rejected_date: when status became Rejected OR ticket was reassigned away.
    """
    target = _normalize_user(target_assignee)
    team_set = {_normalize_user(m) for m in config.team_members}
    rejected_statuses = {s.lower() for s in config.statuses.rejected}
    gerrit_field_aliases = {
        "gerrit_link",
        config.jira_fields.gerrit_link_field.strip().lower(),
    }

    rows: list[AssigneeTicketRow] = []

    for issue in issues:
        sorted_history = sorted(issue.changelog, key=lambda h: h.created)
        assigned_date: Optional[date] = None
        fixed_date: Optional[date] = None
        rejected_date: Optional[date] = None
        outcome = "Open"
        currently_with_target = False

        for entry in sorted_history:
            for item in entry.items:
                field_name = item.field.strip().lower()

                if field_name == "assignee":
                    to_user = _normalize_user(item.to_string)
                    from_user = _normalize_user(item.from_string)

                    if to_user == target:
                        if assigned_date is None:
                            assigned_date = entry.created
                        currently_with_target = True
                    elif (from_user == target or currently_with_target) and to_user != target:
                        currently_with_target = False
                        if to_user not in team_set:
                            rejected_date = entry.created
                            outcome = "Rejected (Reassigned)"

                elif field_name in gerrit_field_aliases and currently_with_target:
                    if item.to_string:
                        fixed_date = entry.created
                        outcome = "Fixed (Gerrit)"

                elif field_name == "status" and currently_with_target:
                    new_status = (item.to_string or "").strip().lower()
                    if new_status in rejected_statuses:
                        rejected_date = entry.created
                        outcome = "Rejected (Status)"

        if assigned_date is None and _normalize_user(issue.assignee) == target:
            assigned_date = issue.created

        if assigned_date is None:
            continue

        if start_date and end_date:
            relevant_dates = [
                d for d in (assigned_date, fixed_date, rejected_date) if d is not None
            ]
            if not any(start_date <= d <= end_date for d in relevant_dates):
                continue

        rows.append(
            AssigneeTicketRow(
                issue_key=issue.issue_key,
                summary=issue.summary,
                labels=list(issue.labels),
                assigned_date=assigned_date,
                fixed_date=fixed_date,
                rejected_date=rejected_date,
                outcome=outcome,
                gerrit_link=issue.gerrit_link,
            )
        )

    return rows