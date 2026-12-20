"""Public API for the UVV Hercules student portal feature."""

from uvv_cli.features.portal.flow import (
    fetch_calendar,
    fetch_curriculum,
    fetch_exams,
    fetch_finance,
    fetch_grades,
    fetch_home,
    fetch_message_detail,
    fetch_messages,
    fetch_portal_snapshot,
    fetch_schedule,
)

__all__ = [
    "fetch_calendar",
    "fetch_curriculum",
    "fetch_exams",
    "fetch_finance",
    "fetch_grades",
    "fetch_home",
    "fetch_message_detail",
    "fetch_messages",
    "fetch_portal_snapshot",
    "fetch_schedule",
]
