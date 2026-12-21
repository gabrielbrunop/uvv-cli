"""I/O flows for authenticating via SSO and querying the UVV Moodle AVA."""

from uvv_cli.features.moodle.core import (
    build_book_print_url,
    parse_moodle_activity,
    parse_moodle_book,
    parse_moodle_course_page,
    parse_moodle_course_state,
    parse_moodle_courses,
    parse_moodle_events,
    parse_moodle_grades,
    parse_moodle_notifications,
    parse_moodle_quiz_review,
    reconcile_closed_courses,
)
from uvv_cli.features.portal import fetch_grades, fetch_home
from uvv_cli.kernel.env import Env
from uvv_cli.kernel.errors import (
    AuthError,
    MoodleError,
    MoodleUnavailableError,
    NetworkError,
    ParseError,
)
from uvv_cli.kernel.ids import MoodleCourseId, MoodleToken
from uvv_cli.kernel.moodle import (
    MoodleActionEvent,
    MoodleActivityDetail,
    MoodleBook,
    MoodleCourse,
    MoodleCourseContent,
    MoodleGradeRow,
    MoodleNotification,
    MoodleQuizReview,
    MoodleSession,
    MoodleSnapshot,
)
from uvv_cli.kernel.portal import GradeRow, PortalHome

_MOODLE_ERRORS = (AuthError, NetworkError, ParseError, MoodleUnavailableError)


def _find_sso_link(home: PortalHome) -> tuple[MoodleToken, str] | MoodleUnavailableError:
    for subject in home.subjects:
        if subject.moodle_token is not None and subject.moodle_url is not None:
            return subject.moodle_token, subject.moodle_url

    return MoodleUnavailableError("No subject on MinhasTurmas has a Moodle SSO link.")


def _establish_moodle_session(
    env: Env,
    home: PortalHome | None = None,
) -> tuple[MoodleSession, PortalHome] | MoodleError:
    resolved_home = home
    if resolved_home is None:
        fetched = fetch_home(env)
        if isinstance(fetched, (AuthError, NetworkError, ParseError)):
            return fetched
        resolved_home = fetched

    sso_link = _find_sso_link(resolved_home)
    if isinstance(sso_link, MoodleUnavailableError):
        return sso_link

    token, login_url = sso_link
    session = env.moodle_establish(token, login_url)
    if isinstance(session, _MOODLE_ERRORS):
        return session

    return session, resolved_home


def fetch_moodle_courses(
    env: Env,
    home: PortalHome | None = None,
    classification: str = "inprogress",
) -> tuple[MoodleCourse, ...] | MoodleError:
    """Fetch enrolled Moodle courses for the requested timeline classification."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established
    session, _ = established

    raw = env.moodle_ajax(
        session.sesskey,
        "core_course_get_enrolled_courses_by_timeline_classification",
        {"classification": classification, "limit": 50, "offset": 0},
    )
    if isinstance(raw, _MOODLE_ERRORS):
        return raw

    return parse_moodle_courses(raw)


def fetch_moodle_events(
    env: Env,
    home: PortalHome | None = None,
    grades: tuple[GradeRow, ...] | None = None,
    limit: int = 30,
) -> tuple[MoodleActionEvent, ...] | MoodleError:
    """Fetch Moodle deadlines reconciled against finalized Boletim subjects."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established
    session, resolved_home = established

    raw = env.moodle_ajax(
        session.sesskey,
        "core_calendar_get_action_events_by_timesort",
        {"limitnum": limit},
    )
    if isinstance(raw, _MOODLE_ERRORS):
        return raw

    events = parse_moodle_events(raw)
    if isinstance(events, ParseError):
        return events

    resolved_grades = grades
    if resolved_grades is None:
        fetched_grades = fetch_grades(env, boletim_path=resolved_home.links.boletim_path)
        resolved_grades = (
            ()
            if isinstance(fetched_grades, (AuthError, NetworkError, ParseError))
            else fetched_grades
        )

    return reconcile_closed_courses(events, resolved_grades)


def fetch_moodle_notifications(
    env: Env,
    home: PortalHome | None = None,
    limit: int = 20,
) -> tuple[MoodleNotification, ...] | MoodleError:
    """Fetch Moodle popup notifications (teacher feedback, grade notices, announcements)."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established
    session, _ = established

    if session.user_id <= 0:
        return ()

    raw = env.moodle_ajax(
        session.sesskey,
        "message_popup_get_popup_notifications",
        {"useridto": session.user_id, "limit": limit, "offset": 0},
    )
    if isinstance(raw, _MOODLE_ERRORS):
        return raw

    return parse_moodle_notifications(raw)


def fetch_moodle_grades(
    env: Env,
    home: PortalHome | None = None,
) -> tuple[MoodleGradeRow, ...] | MoodleError:
    """Fetch Moodle grade overview rows across enrolled courses."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established

    html = env.moodle_get("/grade/report/overview/index.php")
    if isinstance(html, _MOODLE_ERRORS):
        return html

    return parse_moodle_grades(html)


def fetch_moodle_course_content(
    env: Env,
    course_id: MoodleCourseId,
    home: PortalHome | None = None,
) -> MoodleCourseContent | MoodleError:
    """Fetch all sections and activities/files for a single Moodle course."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established
    session, _ = established

    html = env.moodle_get(env.moodle_course_url(course_id))
    if isinstance(html, _MOODLE_ERRORS):
        return html

    fallback = parse_moodle_course_page(html, course_id)
    title = "" if isinstance(fallback, ParseError) else fallback.title

    raw_state = env.moodle_ajax(
        session.sesskey,
        "core_courseformat_get_state",
        {"courseid": int(course_id)},
    )
    if not isinstance(raw_state, _MOODLE_ERRORS):
        state_content = parse_moodle_course_state(raw_state, course_id, title=title)
        if not isinstance(state_content, ParseError):
            return state_content

    return fallback


def fetch_moodle_activity(
    env: Env,
    url_or_path: str,
    home: PortalHome | None = None,
) -> MoodleActivityDetail | MoodleError:
    """Fetch instructions, attachments, status, and feedback for a Moodle activity."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established

    html = env.moodle_get(url_or_path)
    if isinstance(html, _MOODLE_ERRORS):
        return html

    return parse_moodle_activity(html, url_or_path)


def fetch_moodle_quiz_review(
    env: Env,
    review_url_or_path: str,
    home: PortalHome | None = None,
) -> MoodleQuizReview | MoodleError:
    """Fetch questions, selected answers, and professor feedback from a finished quiz review."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established

    html = env.moodle_get(review_url_or_path)
    if isinstance(html, _MOODLE_ERRORS):
        return html

    return parse_moodle_quiz_review(html, review_url_or_path)


def fetch_moodle_book(
    env: Env,
    url_or_cmid: str,
    home: PortalHome | None = None,
) -> MoodleBook | MoodleError:
    """Fetch all chapters of a Moodle course book (apostila) as clean Markdown."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established

    target = build_book_print_url(url_or_cmid)
    html = env.moodle_get(target)
    if isinstance(html, _MOODLE_ERRORS):
        return html

    return parse_moodle_book(html, target)


def fetch_moodle_snapshot(
    env: Env,
    home: PortalHome | None = None,
    grades: tuple[GradeRow, ...] = (),
) -> MoodleSnapshot | MoodleError:
    """Fetch Moodle courses, deadlines, overview grades, and notifications in one session."""
    established = _establish_moodle_session(env, home)
    if isinstance(established, _MOODLE_ERRORS):
        return established
    session, _ = established

    raw_courses = env.moodle_ajax(
        session.sesskey,
        "core_course_get_enrolled_courses_by_timeline_classification",
        {"classification": "inprogress", "limit": 50, "offset": 0},
    )
    if isinstance(raw_courses, _MOODLE_ERRORS):
        return raw_courses

    courses = parse_moodle_courses(raw_courses)
    if isinstance(courses, ParseError):
        return courses

    raw_events = env.moodle_ajax(
        session.sesskey,
        "core_calendar_get_action_events_by_timesort",
        {"limitnum": 30},
    )
    if isinstance(raw_events, _MOODLE_ERRORS):
        return raw_events

    raw_parsed_events = parse_moodle_events(raw_events)
    if isinstance(raw_parsed_events, ParseError):
        return raw_parsed_events
    events = reconcile_closed_courses(raw_parsed_events, grades)

    grades_html = env.moodle_get("/grade/report/overview/index.php")
    if isinstance(grades_html, _MOODLE_ERRORS):
        return grades_html

    moodle_grades = parse_moodle_grades(grades_html)
    if isinstance(moodle_grades, ParseError):
        return moodle_grades

    notifications: tuple[MoodleNotification, ...] = ()
    if session.user_id > 0:
        raw_notifs = env.moodle_ajax(
            session.sesskey,
            "message_popup_get_popup_notifications",
            {"useridto": session.user_id, "limit": 20, "offset": 0},
        )
        if not isinstance(raw_notifs, _MOODLE_ERRORS):
            parsed_notifs = parse_moodle_notifications(raw_notifs)
            if not isinstance(parsed_notifs, ParseError):
                notifications = parsed_notifs

    return MoodleSnapshot(
        courses=courses,
        events=events,
        grades=moodle_grades,
        notifications=notifications,
    )
