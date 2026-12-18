import os
from datetime import date, datetime
from typing import Any, Optional

import requests

from src.models import ChangelogHistory, ChangelogItem, JiraIssue, TeamConfig


def _parse_jira_date(raw: Optional[str]) -> date:
    """Parse Jira ISO-8601 timestamp (e.g. '2026-12-05T14:22:10.000+0100') to date."""
    if not raw:
        return date.today()
    # Handle both '2026-12-05T...' and plain '2026-12-05'
    return datetime.fromisoformat(raw[:10]).date()


def _map_changelog(raw_issue: dict[str, Any]) -> list[ChangelogHistory]:
    """Extract changelog histories from a raw Jira issue payload."""
    histories = raw_issue.get("changelog", {}).get("histories", [])
    result: list[ChangelogHistory] = []

    for h in histories:
        items = [
            ChangelogItem(
                field=item.get("field", ""),
                from_string=item.get("fromString"),
                to_string=item.get("toString"),
            )
            for item in h.get("items", [])
        ]
        if items:
            result.append(
                ChangelogHistory(
                    created=_parse_jira_date(h.get("created")),
                    items=items,
                )
            )
    return result


def map_raw_jira_issue(raw: dict[str, Any], config: TeamConfig) -> JiraIssue:
    """Map a single raw Jira REST API issue dictionary to JiraIssue."""
    fields = raw.get("fields", {})
    gerrit_field = config.jira_fields.gerrit_link_field

    assignee_obj = fields.get("assignee") or {}
    # Jira Cloud uses displayName/accountId, Server/DC uses name
    assignee = assignee_obj.get("name") or assignee_obj.get("displayName")

    priority_obj = fields.get("priority") or {}
    status_obj = fields.get("status") or {}

    fix_versions = [
        v.get("name", "")
        for v in (fields.get("fixVersions") or [])
        if v.get("name")
    ]

    return JiraIssue(
        issue_key=raw.get("key", ""),
        summary=fields.get("summary", ""),
        priority_raw=priority_obj.get("name", "Medium"),
        status=status_obj.get("name", "Open"),
        assignee=assignee,
        created=_parse_jira_date(fields.get("created")),
        updated=_parse_jira_date(fields.get("updated")),
        labels=list(fields.get("labels") or []),
        fix_versions=fix_versions,
        gerrit_link=fields.get(gerrit_field),
        changelog=_map_changelog(raw),
    )


def fetch_jira_issues(
    jql: str,
    config: TeamConfig,
    base_url: Optional[str] = None,
    email: Optional[str] = None,
    api_token: Optional[str] = None,
    page_size: int = 50,
    timeout: int = 30,
) -> list[JiraIssue]:
    """Fetch Jira issues matching JQL with pagination and expand=changelog.

    Reads credentials from environment variables if not passed explicitly:
      - JIRA_URL
      - JIRA_EMAIL (for Jira Cloud Basic Auth; omit for Bearer token on Server/DC)
      - JIRA_API_TOKEN
    """
    url = (base_url or os.getenv("JIRA_URL", "")).rstrip("/")
    token = api_token or os.getenv("JIRA_API_TOKEN", "")
    user_email = email or os.getenv("JIRA_EMAIL")

    if not url or not token:
        raise ValueError(
            "Jira credentials missing. Set JIRA_URL and JIRA_API_TOKEN environment variables."
        )

    search_endpoint = f"{url}/rest/api/2/search"
    headers = {"Accept": "application/json"}
    auth = (user_email, token) if user_email else None
    if not auth:
        headers["Authorization"] = f"Bearer {token}"

    gerrit_field = config.jira_fields.gerrit_link_field
    fields_param = (
        f"summary,priority,status,assignee,created,updated,labels,fixVersions,{gerrit_field}"
    )

    issues: list[JiraIssue] = []
    start_at = 0

    while True:
        params = {
            "jql": jql,
            "startAt": start_at,
            "maxResults": page_size,
            "expand": "changelog",
            "fields": fields_param,
        }
        response = requests.get(
            search_endpoint,
            params=params,
            headers=headers,
            auth=auth,
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()

        raw_issues = payload.get("issues", [])
        for raw in raw_issues:
            issues.append(map_raw_jira_issue(raw, config))

        total = payload.get("total", len(issues))
        start_at += len(raw_issues)
        if not raw_issues or start_at >= total:
            break

    return issues