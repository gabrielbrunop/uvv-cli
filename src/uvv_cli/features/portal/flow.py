"""I/O flows for fetching and acting on the UVV Hercules student portal."""

from dataclasses import replace

from uvv_cli.features.portal.core import (
    build_booking_form_data,
    extract_boleto_token,
    parse_blog_posts,
    parse_boleto_pdf_bytes,
    parse_calendar_events,
    parse_curriculum,
    parse_exam_action_response,
    parse_exam_overview,
    parse_exam_slots,
    parse_finance,
    parse_finance_years,
    parse_grades,
    parse_message_detail,
    parse_messages,
    parse_payment_calculation,
    parse_pix_response,
    parse_portal_home,
    parse_schedule,
)
from uvv_cli.kernel.env import Env
from uvv_cli.kernel.errors import AuthError, NetworkError, ParseError, PortalError
from uvv_cli.kernel.ids import ExamId, MessageId
from uvv_cli.kernel.portal import (
    BillStatus,
    CalendarEvent,
    CurriculumEntry,
    ExamAction,
    ExamActionOutcome,
    ExamBooking,
    ExamScheduleOverview,
    ExamSlot,
    FinancialItem,
    GradeRow,
    MessageDetail,
    MessageSummary,
    PaymentDetails,
    PixCharge,
    PixMode,
    PortalHome,
    PortalSnapshot,
    Schedule,
    Subject,
)

_PORTAL_ERRORS = (AuthError, NetworkError, ParseError)


def _split_period(period: str) -> tuple[str, str] | None:
    parts = period.split("/")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return parts[0], parts[1]
    return None


def _resolve_boleto_token(env: Env, boleto_url_or_token: str | None) -> str | PortalError:
    if boleto_url_or_token is not None and boleto_url_or_token.strip():
        return extract_boleto_token(boleto_url_or_token)

    items = fetch_finance(env)
    if isinstance(items, _PORTAL_ERRORS):
        return items

    for item in items:
        if item.status in (BillStatus.OVERDUE, BillStatus.OPEN) and item.boleto_url:
            return extract_boleto_token(item.boleto_url)

    return ParseError(
        source="/Aluno/Extrato/",
        message="No open installment with a boleto link was found.",
    )


def fetch_home(env: Env, period: str | None = None) -> PortalHome | PortalError:
    """Fetch /Aluno/MinhasTurmas/ and enrich subjects with recent blog posts."""
    params = {"y": period} if period else None
    html = env.portal_get("/Aluno/MinhasTurmas/", params)
    if isinstance(html, _PORTAL_ERRORS):
        return html

    home = parse_portal_home(html)
    if isinstance(home, ParseError):
        return home

    enriched: list[Subject] = []
    for subject in home.subjects:
        if subject.blog_token is None:
            enriched.append(subject)
            continue

        raw = env.portal_get(
            "/Ajax/GetTopPostsFromBlog",
            {"parametros": str(subject.blog_token), "topCount": "5"},
        )
        if isinstance(raw, _PORTAL_ERRORS):
            enriched.append(subject)
            continue

        posts = parse_blog_posts(raw)
        if isinstance(posts, ParseError):
            enriched.append(subject)
            continue

        enriched.append(replace(subject, recent_posts=posts))

    return replace(home, subjects=tuple(enriched))


def fetch_grades(
    env: Env,
    boletim_path: str | None = None,
    period: str | None = None,
) -> tuple[GradeRow, ...] | PortalError:
    """Fetch the Boletim grade report for the active or requested semester."""
    path = boletim_path
    if path is None:
        home = fetch_home(env)
        if isinstance(home, _PORTAL_ERRORS):
            return home
        path = home.links.boletim_path

    if path is None:
        return ()

    params: dict[str, str] | None = None
    if period:
        split = _split_period(period)
        if split is not None:
            params = {"year": split[0], "sem": split[1], "exib": "oficial"}

    html = env.portal_get(path, params)
    if isinstance(html, _PORTAL_ERRORS):
        return html

    return parse_grades(html)


def fetch_schedule(env: Env) -> Schedule | PortalError:
    """Fetch the QuadroDeHorarios timetable and subject legend."""
    html = env.portal_get("/Aluno/QuadroDeHorarios/", None)
    if isinstance(html, _PORTAL_ERRORS):
        return html

    return parse_schedule(html)


def fetch_calendar(
    env: Env,
    active_period: str | None = None,
) -> tuple[CalendarEvent, ...] | PortalError:
    """Fetch academic calendar events for the given or active semester."""
    period = active_period
    if not period:
        home = fetch_home(env)
        if isinstance(home, _PORTAL_ERRORS):
            return home
        period = home.active_period

    split = _split_period(period)
    if split is None:
        return ()

    raw = env.portal_get(
        "/Calendario/ObterEventos",
        {"ano": split[0], "semestre": split[1], "tipos": "1,2,3,4,5"},
    )
    if isinstance(raw, _PORTAL_ERRORS):
        return raw

    return parse_calendar_events(raw)


def fetch_messages(env: Env) -> tuple[MessageSummary, ...] | PortalError:
    """Fetch institutional inbox messages."""
    html = env.portal_get("/Aluno/Mensagens/", None)
    if isinstance(html, _PORTAL_ERRORS):
        return html

    return parse_messages(html)


def fetch_message_detail(env: Env, message_id: MessageId) -> MessageDetail | PortalError:
    """Fetch the full body of a specific institutional message."""
    html = env.portal_get("/Aluno/Mensagens/", {"mId": str(message_id)})
    if isinstance(html, _PORTAL_ERRORS):
        return html

    return parse_message_detail(html, message_id)


def fetch_finance(env: Env) -> tuple[FinancialItem, ...] | PortalError:
    """Fetch financial ledger rows across all available years on /Aluno/Extrato/."""
    html = env.portal_get("/Aluno/Extrato/", None)
    if isinstance(html, _PORTAL_ERRORS):
        return html

    current_items = parse_finance(html)
    if isinstance(current_items, ParseError):
        return current_items

    current_year, years = parse_finance_years(html)
    merged: list[FinancialItem] = []
    seen_keys: set[str] = set()

    for year in years:
        if year == current_year:
            continue

        year_html = env.portal_get("/Aluno/Extrato/", {"year": year})
        if isinstance(year_html, _PORTAL_ERRORS):
            continue

        year_items = parse_finance(year_html)
        if isinstance(year_items, ParseError):
            continue

        for item in year_items:
            if item.key not in seen_keys:
                seen_keys.add(item.key)
                merged.append(item)

    for item in current_items:
        if item.key not in seen_keys:
            seen_keys.add(item.key)
            merged.append(item)

    return tuple(merged)


def fetch_pix(
    env: Env,
    boleto_url_or_token: str | None = None,
    mode: PixMode = PixMode.REUSE,
) -> PixCharge | PortalError:
    """Request a PIX charge for an open installment via /Pagamento/GerarPix."""
    token = _resolve_boleto_token(env, boleto_url_or_token)
    if isinstance(token, _PORTAL_ERRORS):
        return token

    recreate = mode is PixMode.RECREATE
    raw = env.portal_post_json(
        "/Pagamento/GerarPix",
        {"parametros": token, "recriar": recreate},
    )
    if isinstance(raw, _PORTAL_ERRORS):
        return raw

    return parse_pix_response(raw)


def fetch_payment_details(
    env: Env,
    boleto_url_or_token: str | None = None,
    pix_mode: PixMode = PixMode.REUSE,
) -> PaymentDetails | PortalError:
    """Fetch updated amount, PIX charge (if enabled), and boleto digitable line."""
    token = _resolve_boleto_token(env, boleto_url_or_token)
    if isinstance(token, _PORTAL_ERRORS):
        return token

    calc_raw = env.portal_get("/Pagamento/CalcularValorAPagar", {"parametros": token})
    calculation = None
    if not isinstance(calc_raw, _PORTAL_ERRORS):
        parsed_calc = parse_payment_calculation(calc_raw)
        if not isinstance(parsed_calc, ParseError):
            calculation = parsed_calc

    pix_res = fetch_pix(env, boleto_url_or_token=token, mode=pix_mode)
    pix: PixCharge | None = None
    pix_reason: str | None = None
    if isinstance(pix_res, _PORTAL_ERRORS):
        pix_reason = pix_res.message
    else:
        pix = pix_res

    barcode = None
    pdf_bytes = env.portal_get_bytes(f"/Aluno/Boleto/{token}", None)
    if not isinstance(pdf_bytes, _PORTAL_ERRORS):
        parsed_pdf = parse_boleto_pdf_bytes(pdf_bytes)
        if not isinstance(parsed_pdf, ParseError):
            barcode, pdf_pix = parsed_pdf
            if pix is None and pdf_pix is not None:
                pix = PixCharge(
                    copy_paste=pdf_pix,
                    qr_url=None,
                    expires_at="",
                    amount=calculation.formatted_amount if calculation is not None else "",
                    message="Extracted from boleto PDF.",
                )
                pix_reason = None

    return PaymentDetails(
        boleto_token=token,
        calculation=calculation,
        pix=pix,
        pix_unavailable_reason=pix_reason,
        barcode=barcode,
    )


def fetch_curriculum(env: Env) -> tuple[CurriculumEntry, ...] | PortalError:
    """Fetch full curriculum/transcript entries from /Aluno/Historico/."""
    html = env.portal_get("/Aluno/Historico/", None)
    if isinstance(html, _PORTAL_ERRORS):
        return html

    return parse_curriculum(html)


def fetch_exam_overview(
    env: Env,
    period: str | None = None,
) -> ExamScheduleOverview | PortalError:
    """Fetch exam-eligible subjects and current bookings for a semester."""
    resolved_period = period
    if not resolved_period:
        home = fetch_home(env)
        if isinstance(home, _PORTAL_ERRORS):
            return home
        resolved_period = home.active_period

    params = {"selectedEnturmacao": resolved_period} if resolved_period else None
    raw = env.portal_get("/AgendamentoProva/CarregarDisciplinasAgendamentoProva", params)
    if isinstance(raw, _PORTAL_ERRORS):
        return raw

    return parse_exam_overview(raw, period=resolved_period or "")


def fetch_exams(
    env: Env,
    period: str | None = None,
) -> tuple[ExamBooking, ...] | PortalError:
    """Fetch scheduled exams for the active or requested semester."""
    overview = fetch_exam_overview(env, period=period)
    if isinstance(overview, _PORTAL_ERRORS):
        return overview
    return overview.bookings


def fetch_exam_slots(
    env: Env,
    subject_offer_id: int,
    polo_id: int | None = None,
) -> tuple[ExamSlot, ...] | PortalError:
    """Fetch available exam slots for a subject offer ID, optionally filtered by campus."""
    raw = env.portal_post_json(
        "/AgendamentoProva/GetCalendario3",
        {
            "idAgendamento": 0,
            "idDisciplinaOferta": subject_offer_id,
            "ano": 0,
            "mes": 0,
            "dia": 0,
        },
    )
    if isinstance(raw, _PORTAL_ERRORS):
        return raw

    slots = parse_exam_slots(raw)
    if isinstance(slots, ParseError):
        return slots

    if polo_id is not None:
        return tuple(slot for slot in slots if slot.polo_id == polo_id)
    return slots


def book_exam(
    env: Env,
    subject_offer_id: int,
    slot_key: str,
    period: str | None = None,
    existing_booking_id: int = 0,
) -> ExamActionOutcome | PortalError:
    """Book (or reschedule) an exam slot for a subject offer ID."""
    overview = fetch_exam_overview(env, period=period)
    if isinstance(overview, _PORTAL_ERRORS):
        return overview

    subject = next(
        (s for s in overview.subjects if s.subject_offer_id == subject_offer_id),
        None,
    )
    if subject is None:
        return ParseError(
            source="/AgendamentoProva/Agendar",
            message=f"Subject offer {subject_offer_id} not found for period {overview.period}.",
        )

    slots = fetch_exam_slots(env, subject_offer_id=subject_offer_id)
    if isinstance(slots, _PORTAL_ERRORS):
        return slots

    chosen = next((s for s in slots if s.slot_key == slot_key), None)
    if chosen is None:
        return ParseError(
            source="/AgendamentoProva/Agendar",
            message=f"Slot key {slot_key!r} not found in available exam slots.",
        )

    form_data = build_booking_form_data(
        subject=subject,
        slot=chosen,
        period=overview.period,
        existing_booking_id=existing_booking_id,
    )
    raw = env.portal_post_form("/AgendamentoProva/Agendar", form_data)
    if isinstance(raw, _PORTAL_ERRORS):
        return raw

    return parse_exam_action_response(raw, ExamAction.BOOKED)


def cancel_exam(env: Env, exam_id: ExamId) -> ExamActionOutcome | PortalError:
    """Cancel an existing exam booking by its IdAgendamentoProva."""
    raw = env.portal_post_form(
        "/AgendamentoProva/ExcluirAgendamentoDeProva",
        {"idAgendamentoProva": str(exam_id)},
    )
    if isinstance(raw, _PORTAL_ERRORS):
        return raw

    return parse_exam_action_response(raw, ExamAction.CANCELLED)


def _enrich_open_bills(
    env: Env,
    items: tuple[FinancialItem, ...],
) -> tuple[FinancialItem, ...]:
    enriched: list[FinancialItem] = []
    for item in items:
        if item.status not in (BillStatus.OPEN, BillStatus.OVERDUE) or not item.boleto_url:
            enriched.append(item)
            continue

        details = fetch_payment_details(env, boleto_url_or_token=item.boleto_url)
        if isinstance(details, _PORTAL_ERRORS):
            enriched.append(item)
            continue

        enriched.append(
            replace(
                item,
                barcode_formatted=details.barcode.formatted if details.barcode else None,
                barcode_digits=details.barcode.digits if details.barcode else None,
                pix_code=details.pix.copy_paste if details.pix else None,
            )
        )
    return tuple(enriched)


def fetch_portal_snapshot(env: Env) -> PortalSnapshot | PortalError:
    """Collect a complete structured snapshot of all Hercules portal sections."""
    home = fetch_home(env)
    if isinstance(home, _PORTAL_ERRORS):
        return home

    grades = fetch_grades(env, boletim_path=home.links.boletim_path)
    if isinstance(grades, _PORTAL_ERRORS):
        return grades

    schedule = fetch_schedule(env)
    if isinstance(schedule, _PORTAL_ERRORS):
        return schedule

    calendar_res = fetch_calendar(env, active_period=home.active_period)
    calendar = () if isinstance(calendar_res, _PORTAL_ERRORS) else calendar_res

    messages_raw = fetch_messages(env)
    if isinstance(messages_raw, _PORTAL_ERRORS):
        return messages_raw

    enriched_messages: list[MessageSummary] = []
    for idx, msg in enumerate(messages_raw):
        if idx >= 10:
            enriched_messages.append(msg)
            continue

        detail = fetch_message_detail(env, msg.message_id)
        if isinstance(detail, _PORTAL_ERRORS):
            enriched_messages.append(msg)
            continue

        lines = detail.body_text.splitlines()
        if lines and lines[0].strip().lower() == msg.title.strip().lower():
            body = "\n".join(lines[1:]).strip()
        else:
            body = detail.body_text.strip()
        enriched_messages.append(replace(msg, body_text=body))

    messages = tuple(enriched_messages)

    finance_raw = fetch_finance(env)
    if isinstance(finance_raw, _PORTAL_ERRORS):
        return finance_raw
    finance = _enrich_open_bills(env, finance_raw)

    curriculum = fetch_curriculum(env)
    if isinstance(curriculum, _PORTAL_ERRORS):
        return curriculum

    exams_res = fetch_exams(env, period=home.active_period)
    exams = () if isinstance(exams_res, _PORTAL_ERRORS) else exams_res

    return PortalSnapshot(
        home=home,
        grades=grades,
        schedule=schedule,
        calendar=calendar,
        messages=messages,
        finance=finance,
        curriculum=curriculum,
        exams=exams,
    )
