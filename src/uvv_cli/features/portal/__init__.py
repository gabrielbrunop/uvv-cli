"""Public API for the UVV Hercules student portal feature."""

from uvv_cli.features.portal.flow import (
    book_exam,
    cancel_exam,
    fetch_calendar,
    fetch_curriculum,
    fetch_exam_overview,
    fetch_exam_slots,
    fetch_exams,
    fetch_finance,
    fetch_grades,
    fetch_home,
    fetch_message_detail,
    fetch_messages,
    fetch_payment_details,
    fetch_pix,
    fetch_portal_snapshot,
    fetch_schedule,
)

__all__ = [
    "book_exam",
    "cancel_exam",
    "fetch_calendar",
    "fetch_curriculum",
    "fetch_exam_overview",
    "fetch_exam_slots",
    "fetch_exams",
    "fetch_finance",
    "fetch_grades",
    "fetch_home",
    "fetch_message_detail",
    "fetch_messages",
    "fetch_payment_details",
    "fetch_pix",
    "fetch_portal_snapshot",
    "fetch_schedule",
]
