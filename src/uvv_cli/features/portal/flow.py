"""I/O flows for fetching structured data from the UVV Hercules portal."""

from dataclasses import replace

from uvv_cli.features.portal.core import (
    parse_blog_posts,
    parse_calendar_events,
    parse_curriculum,
    parse_exams,
    parse_finance,
    parse_finance_years,
    parse_grades,
    parse_message_detail,
    parse_messages,
    parse_portal_home,
    parse_schedule,
)
from uvv_cli.kernel.env import Env
from uvv_cli.kernel.errors import AuthError, NetworkError, ParseError, PortalError
from uvv_cli.kernel.ids import MessageId
from uvv_cli.kernel.portal import (
    CalendarEvent,
    CurriculumEntry,
    ExamBooking,
    FinancialItem,
    GradeRow,
    MessageDetail,
    MessageSummary,
    PortalHome,
    PortalSnapshot,
    Schedule,
    Subject,
)


def _split_period(period: str) -> tuple[str, str] | None:
    parts = period.split("/")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return parts[0], parts[1]
    return None


def fetch_home(env: Env, period: str | None = None) -> PortalHome | PortalError:
    """Fetch /Aluno/MinhasTurmas/ and enrich subjects with recent blog posts."""
    params = {"y": period} if period else None
    html = env.portal_get("/Aluno/MinhasTurmas/", params)
    if isinstance(html, (AuthError, NetworkError, ParseError)):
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
        if isinstance(raw, (AuthError, NetworkError, ParseError)):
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
        if isinstance(home, (AuthError, NetworkError, ParseError)):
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
    if isinstance(html, (AuthError, NetworkError, ParseError)):
        return html

    return parse_grades(html)


def fetch_schedule(env: Env) -> Schedule | PortalError:
    """Fetch the QuadroDeHorarios timetable and subject legend."""
    html = env.portal_get("/Aluno/QuadroDeHorarios/", None)
    if isinstance(html, (AuthError, NetworkError, ParseError)):
        return html

    return parse_schedule(html)


def fetch_calendar(
    env: Env, active_period: str | None = None
) -> tuple[CalendarEvent, ...] | PortalError:
    """Fetch academic calendar events for the given or active semester."""
    period = active_period
    if not period:
        home = fetch_home(env)
        if isinstance(home, (AuthError, NetworkError, ParseError)):
            return home
        period = home.active_period

    split = _split_period(period)
    if split is None:
        return ()

    raw = env.portal_get(
        "/Calendario/ObterEventos",
        {"ano": split[0], "semestre": split[1], "tipos": "1,2,3,4,5"},
    )
    if isinstance(raw, (AuthError, NetworkError, ParseError)):
        return raw

    return parse_calendar_events(raw)


def fetch_messages(env: Env) -> tuple[MessageSummary, ...] | PortalError:
    """Fetch institutional inbox messages."""
    html = env.portal_get("/Aluno/Mensagens/", None)
    if isinstance(html, (AuthError, NetworkError, ParseError)):
        return html

    return parse_messages(html)


def fetch_message_detail(env: Env, message_id: MessageId) -> MessageDetail | PortalError:
    """Fetch the full body of a specific institutional message."""
    html = env.portal_get("/Aluno/Mensagens/", {"mId": str(message_id)})
    if isinstance(html, (AuthError, NetworkError, ParseError)):
        return html

    return parse_message_detail(html, message_id)


def fetch_finance(env: Env) -> tuple[FinancialItem, ...] | PortalError:
    """Fetch financial ledger rows across all available years on /Aluno/Extrato/."""
    html = env.portal_get("/Aluno/Extrato/", None)
    if isinstance(html, (AuthError, NetworkError, ParseError)):
        return html

    current_items = parse_finance(html)
    if isinstance(current_items, ParseError):
        return current_items

    current_year, years = parse_finance_years(html)
    merged: list[FinancialItem] = []
    seen_keys: set[str] = set()

    # Query extra years (such as next year's re-enrollment) before the default year.
    for year in years:
        if year == current_year:
            continue

        year_html = env.portal_get("/Aluno/Extrato/", {"year": year})
        if isinstance(year_html, (AuthError, NetworkError, ParseError)):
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


def fetch_curriculum(env: Env) -> tuple[CurriculumEntry, ...] | PortalError:
    """Fetch full curriculum/transcript entries from /Aluno/Historico/."""
    html = env.portal_get("/Aluno/Historico/", None)
    if isinstance(html, (AuthError, NetworkError, ParseError)):
        return html

    return parse_curriculum(html)


def fetch_exams(env: Env) -> tuple[ExamBooking, ...] | PortalError:
    """Fetch scheduled exams from /AgendamentoProva/CarregarDisciplinasAgendamentoProva."""
    raw = env.portal_get("/AgendamentoProva/CarregarDisciplinasAgendamentoProva", None)
    if isinstance(raw, (AuthError, NetworkError, ParseError)):
        return raw

    return parse_exams(raw)


def fetch_portal_snapshot(env: Env) -> PortalSnapshot | PortalError:
    """Collect a complete structured snapshot of all Hercules portal sections."""
    home = fetch_home(env)
    if isinstance(home, (AuthError, NetworkError, ParseError)):
        return home

    grades = fetch_grades(env, boletim_path=home.links.boletim_path)
    if isinstance(grades, (AuthError, NetworkError, ParseError)):
        return grades

    schedule = fetch_schedule(env)
    if isinstance(schedule, (AuthError, NetworkError, ParseError)):
        return schedule

    calendar_res = fetch_calendar(env, active_period=home.active_period)
    calendar = (
        () if isinstance(calendar_res, (AuthError, NetworkError, ParseError)) else calendar_res
    )

    messages = fetch_messages(env)
    if isinstance(messages, (AuthError, NetworkError, ParseError)):
        return messages

    finance = fetch_finance(env)
    if isinstance(finance, (AuthError, NetworkError, ParseError)):
        return finance

    curriculum = fetch_curriculum(env)
    if isinstance(curriculum, (AuthError, NetworkError, ParseError)):
        return curriculum

    exams_res = fetch_exams(env)
    exams = () if isinstance(exams_res, (AuthError, NetworkError, ParseError)) else exams_res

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
