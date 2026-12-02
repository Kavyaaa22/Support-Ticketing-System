"""Application constants and domain configuration."""

from datetime import timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

CATEGORIES = (
    "Payment",
    "Profile change",
    "Survey issue",
    "Eligibility",
    "Other",
)

PRIORITIES = ("High", "Medium", "Low")

STATUSES = (
    "Open",
    "In Progress",
    "Resolved",
    "Closed",
    "Reopened",
    "Escalated",
)

ACTIVE_SLA_STATUSES = ("Open", "In Progress", "Reopened")

ROLES = ("member", "agent", "head")

CATEGORY_DEFAULT_PRIORITY = {
    "Payment": "High",
    "Survey issue": "High",
    "Eligibility": "Medium",
    "Profile change": "Medium",
    "Other": "Low",
}

DEFAULT_TAT_HOURS = {
    "High": 4,
    "Medium": 24,
    "Low": 48,
}

DEFAULT_REOPEN_WINDOW_DAYS = 7
DEFAULT_MAX_REOPEN_COUNT = 2
DEFAULT_AUTO_CLOSE_DAYS = 5
WORKING_HOURS_MODE = "high_24x7_ops_hours"

# Extended operations hours for Medium/Low TAT: Mon (0) - Sat (5), 09:00 - 20:00 IST
OPS_START_HOUR = 9
OPS_END_HOUR = 20
OPS_OFF_WEEKDAY = 6  # Sunday

TICKET_CODE_PREFIX = "TKT"
