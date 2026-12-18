from datetime import date

from src.analyzer import analyze_issue, analyze_issues
from src.models import (
    ChangelogHistory,
    ChangelogItem,
    JiraIssue,
    TeamConfig,
)


def _sample_config() -> TeamConfig:
    return TeamConfig(
        team_name="Test QA Team",
        team_members=["m.schmidt", "k.mueller"],
        jira_fields={
            "gerrit_link_field": "customfield_10085",
            "root_cause_field": "customfield_10042",
        },
        statuses={
            "open": ["Open", "In Progress"],
            "fixed": ["Resolved", "Closed"],
            "rejected": ["Rejected"],
        },
        priority_mapping={"critical_values": ["Critical", "Blocker"]},
        domain_label_prefixes=["domain:", "prio:"],
    )


def test_fixed_requires_gerrit_link():
    cfg = _sample_config()
    issue_with_gerrit = JiraIssue(
        issue_key="AUTO-1",
        summary="BT drop",
        priority_raw="Critical",
        status="Resolved",
        assignee="m.schmidt",
        created=date(2026, 12, 1),
        updated=date(2026, 12, 5),
        gerrit_link="https://gerrit.example.com/c/+/123",
        changelog=[
            ChangelogHistory(
                created=date(2026, 12, 2),
                items=[
                    ChangelogItem(
                        field="assignee",
                        from_string="triage.bot",
                        to_string="m.schmidt",
                    )
                ],
            ),
            ChangelogHistory(
                created=date(2026, 12, 5),
                items=[
                    ChangelogItem(
                        field="status",
                        from_string="In Progress",
                        to_string="Resolved",
                    )
                ],
            ),
        ],
    )
    issue_without_gerrit = issue_with_gerrit.model_copy(
        update={"issue_key": "AUTO-2", "gerrit_link": None}
    )

    assert analyze_issue(issue_with_gerrit, cfg).outcome == "Fixed (Gerrit)"
    assert analyze_issue(issue_without_gerrit, cfg).outcome == "Open"


def test_rejected_by_status_vs_reassigned():
    cfg = _sample_config()
    rejected_status = JiraIssue(
        issue_key="AUTO-3",
        summary="Invalid bug",
        priority_raw="Medium",
        status="Rejected",
        assignee="m.schmidt",
        created=date(2026, 12, 1),
        updated=date(2026, 12, 4),
        labels=["domain:hmi", "unrelated_label"],
        changelog=[
            ChangelogHistory(
                created=date(2026, 12, 2),
                items=[
                    ChangelogItem(
                        field="assignee",
                        from_string="triage.bot",
                        to_string="m.schmidt",
                    )
                ],
            ),
            ChangelogHistory(
                created=date(2026, 12, 4),
                items=[
                    ChangelogItem(
                        field="status", from_string="Open", to_string="Rejected"
                    )
                ],
            ),
        ],
    )
    rejected_reassign = JiraIssue(
        issue_key="AUTO-4",
        summary="Belongs to vendor",
        priority_raw="High",
        status="Open",
        assignee="ext.vendor",
        created=date(2026, 12, 1),
        updated=date(2026, 12, 4),
        changelog=[
            ChangelogHistory(
                created=date(2026, 12, 2),
                items=[
                    ChangelogItem(
                        field="assignee",
                        from_string="triage.bot",
                        to_string="k.mueller",
                    )
                ],
            ),
            ChangelogHistory(
                created=date(2026, 12, 4),
                items=[
                    ChangelogItem(
                        field="assignee",
                        from_string="k.mueller",
                        to_string="ext.vendor",
                    )
                ],
            ),
        ],
    )

    res_status = analyze_issue(rejected_status, cfg)
    res_reassign = analyze_issue(rejected_reassign, cfg)

    assert res_status.outcome == "Rejected (Status)"
    assert res_status.priority_group == "Other"
    assert res_status.domain_labels == ["domain:hmi"]
    assert res_reassign.outcome == "Rejected (Reassigned)"


def test_external_issue_excluded():
    cfg = _sample_config()
    external = JiraIssue(
        issue_key="AUTO-5",
        summary="Other team ticket",
        priority_raw="Critical",
        status="Open",
        assignee="ext.vendor",
        created=date(2026, 12, 1),
        updated=date(2026, 12, 3),
        changelog=[],
    )
    assert analyze_issues([external], cfg) == []