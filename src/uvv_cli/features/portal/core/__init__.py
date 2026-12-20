"""Pure HTML and JSON parsers for the UVV Hercules student portal."""

from uvv_cli.features.portal.core.academic import (
    parse_calendar_events,
    parse_curriculum,
    parse_exams,
    parse_grades,
    parse_schedule,
)
from uvv_cli.features.portal.core.exams import (
    build_booking_form_data,
    parse_exam_action_response,
    parse_exam_overview,
    parse_exam_slots,
)
from uvv_cli.features.portal.core.home import parse_blog_posts, parse_portal_home
from uvv_cli.features.portal.core.inbox import (
    parse_finance,
    parse_finance_years,
    parse_message_detail,
    parse_messages,
)
from uvv_cli.features.portal.core.payment import (
    extract_boleto_token,
    parse_boleto_barcode_from_text,
    parse_boleto_pdf_bytes,
    parse_payment_calculation,
    parse_pix_response,
)

__all__ = [
    "build_booking_form_data",
    "extract_boleto_token",
    "parse_blog_posts",
    "parse_boleto_barcode_from_text",
    "parse_boleto_pdf_bytes",
    "parse_calendar_events",
    "parse_curriculum",
    "parse_exam_action_response",
    "parse_exam_overview",
    "parse_exam_slots",
    "parse_exams",
    "parse_finance",
    "parse_finance_years",
    "parse_grades",
    "parse_message_detail",
    "parse_messages",
    "parse_payment_calculation",
    "parse_pix_response",
    "parse_portal_home",
    "parse_schedule",
]
