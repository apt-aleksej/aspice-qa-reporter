from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field


class JiraFieldsConfig(BaseModel):
    gerrit_link_field: str = "customfield_10085"
    root_cause_field: str = "customfield_10042"


class StatusesConfig(BaseModel):
    open: list[str]
    fixed: list[str]
    rejected: list[str]


class PriorityMappingConfig(BaseModel):
    critical_values: list[str]
    default_other: str = "Other"


class AspiceThresholdsConfig(BaseModel):
    stale_days_critical: int = 14
    reject_rate_warning_pct: float = 25.0


class TeamConfig(BaseModel):
    """Configuration defining team ownership, Jira custom fields, and rules."""

    team_name: str
    team_members: list[str]
    jira_fields: JiraFieldsConfig
    statuses: StatusesConfig
    priority_mapping: PriorityMappingConfig
    domain_label_prefixes: list[str] = Field(default_factory=list)
    aspice_thresholds: AspiceThresholdsConfig = Field(
        default_factory=AspiceThresholdsConfig
    )


class ChangelogItem(BaseModel):
    """Represents a single field transition inside a Jira changelog entry."""

    field: str
    from_string: Optional[str] = None
    to_string: Optional[str] = None


class ChangelogHistory(BaseModel):
    """Represents a timestamped change event in Jira issue history."""

    created: date
    items: list[ChangelogItem] = Field(default_factory=list)


class JiraIssue(BaseModel):
    """Normalized Jira defect issue with metadata and changelog history."""

    issue_key: str
    summary: str
    issue_type: str = "Bug"
    priority_raw: str
    status: str
    assignee: Optional[str] = None
    created: date
    updated: date
    fix_versions: list[str] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)
    gerrit_link: Optional[str] = None
    root_cause: Optional[str] = None
    linked_test_case: Optional[str] = None
    linked_requirement: Optional[str] = None
    changelog: list[ChangelogHistory] = Field(default_factory=list)


class TicketAnalysis(BaseModel):
    """Analyzed outcome for a single Jira defect relative to our team."""

    issue_key: str
    summary: str
    priority_group: Literal["Critical", "Other"]
    domain_labels: list[str] = Field(default_factory=list)
    current_status: str
    current_assignee: Optional[str] = None
    fix_versions: list[str] = Field(default_factory=list)
    gerrit_link: Optional[str] = None
    inflow_date: Optional[date] = None
    outcome: Literal[
        "Fixed (Gerrit)",
        "Rejected (Status)",
        "Rejected (Reassigned)",
        "Open",
        "External",
    ]
    outcome_date: Optional[date] = None


class AspiceFinding(BaseModel):
    """A single ASPICE SUP.9 or SWE.6 compliance finding on a ticket."""

    issue_key: str
    process_area: Literal["SUP.9", "SWE.6"]
    severity: Literal["ERROR", "WARNING"]
    rule_id: str
    message: str


class QualityGateSummary(BaseModel):
    """Aggregated summary metrics and ASPICE Quality Gate verdict."""

    verdict: Literal["GO", "CONDITIONAL GO", "NO-GO"]
    total_inflow: int
    fixed_with_gerrit: int
    rejected_status: int
    rejected_reassigned: int
    open_count: int
    open_critical_count: int
    reject_rate_pct: float = Field(ge=0.0, le=100.0)
    traceability_coverage_pct: float = Field(ge=0.0, le=100.0)
    error_count: int
    warning_count: int

class AssigneeTicketRow(BaseModel):
    """Row representing a single ticket handled by a specific assignee."""

    issue_key: str
    summary: str
    labels: list[str] = Field(default_factory=list)
    assigned_date: Optional[date] = None
    fixed_date: Optional[date] = None  # Date when Gerrit reference was attached
    rejected_date: Optional[date] = None  # Status -> Rejected or reassigned away
    outcome: Literal[
        "Fixed (Gerrit)",
        "Rejected (Status)",
        "Rejected (Reassigned)",
        "Open",
    ]
    gerrit_link: Optional[str] = None