"""Pure HTML and JSON parsers for the UVV Hercules student portal."""

from uvv_cli.features.portal.core.academic import (
    parse_calendar_events,
    parse_curriculum,
    parse_exams,
    parse_grades,
    parse_schedule,
)
from uvv_cli.features.portal.core.home import parse_blog_posts, parse_portal_home
from uvv_cli.features.portal.core.inbox import (
    parse_finance,
    parse_finance_years,
    parse_message_detail,
    parse_messages,
)

__all__ = [
    "parse_blog_posts",
    "parse_calendar_events",
    "parse_curriculum",
    "parse_exams",
    "parse_finance",
    "parse_finance_years",
    "parse_grades",
    "parse_message_detail",
    "parse_messages",
    "parse_portal_home",
    "parse_schedule",
]
