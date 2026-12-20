"""I/O flows for authenticating via SSO and querying the UVV Moodle AVA."""

from uvv_cli.features.moodle.core import (
    parse_moodle_course_page,
    parse_moodle_courses,
    parse_moodle_events,
    parse_moodle_grades,
)
from uvv_cli.features.portal import fetch_home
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
    MoodleCourse,
    MoodleCourseContent,
    MoodleGradeRow,
    MoodleSnapshot,
)
from uvv_cli.kernel.portal import PortalHome


def _find_sso_link(home: PortalHome) -> tuple[MoodleToken, str] | MoodleUnavailableError:
    for subject in home.subjects:
        if subject.moodle_token is not None and subject.moodle_url is not None:
            return subject.moodle_token, subject.moodle_url

    return MoodleUnavailableError("No subject on MinhasTurmas has a Moodle SSO link.")


def _establish_moodle_session(env: Env, home: PortalHome | None = None) -> str | MoodleError:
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
    return env.moodle_establish(token, login_url)


def fetch_moodle_courses(
    env: Env,
    home: PortalHome | None = None,
    classification: str = "inprogress",
) -> tuple[MoodleCourse, ...] | MoodleError:
    """Fetch enrolled Moodle courses for the requested timeline classification."""
    sesskey = _establish_moodle_session(env, home)
    if isinstance(sesskey, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return sesskey

    raw = env.moodle_ajax(
        sesskey,
        "core_course_get_enrolled_courses_by_timeline_classification",
        {"classification": classification, "limit": 50, "offset": 0},
    )
    if isinstance(raw, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return raw

    return parse_moodle_courses(raw)


def fetch_moodle_events(
    env: Env,
    home: PortalHome | None = None,
    limit: int = 30,
) -> tuple[MoodleActionEvent, ...] | MoodleError:
    """Fetch upcoming and overdue Moodle deadlines sorted by due date."""
    sesskey = _establish_moodle_session(env, home)
    if isinstance(sesskey, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return sesskey

    raw = env.moodle_ajax(
        sesskey,
        "core_calendar_get_action_events_by_timesort",
        {"limitnum": limit},
    )
    if isinstance(raw, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return raw

    return parse_moodle_events(raw)


def fetch_moodle_grades(
    env: Env, home: PortalHome | None = None
) -> tuple[MoodleGradeRow, ...] | MoodleError:
    """Fetch Moodle grade overview rows across enrolled courses."""
    sesskey = _establish_moodle_session(env, home)
    if isinstance(sesskey, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return sesskey

    html = env.moodle_get("/grade/report/overview/index.php")
    if isinstance(html, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return html

    return parse_moodle_grades(html)


def fetch_moodle_course_content(
    env: Env,
    course_id: MoodleCourseId,
    home: PortalHome | None = None,
) -> MoodleCourseContent | MoodleError:
    """Fetch sections and activities/files for a single Moodle course."""
    sesskey = _establish_moodle_session(env, home)
    if isinstance(sesskey, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return sesskey

    html = env.moodle_get(env.moodle_course_url(course_id))
    if isinstance(html, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return html

    return parse_moodle_course_page(html, course_id)


def fetch_moodle_snapshot(env: Env, home: PortalHome | None = None) -> MoodleSnapshot | MoodleError:
    """Fetch Moodle courses, upcoming action events, and overview grades in one session."""
    sesskey = _establish_moodle_session(env, home)
    if isinstance(sesskey, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return sesskey

    raw_courses = env.moodle_ajax(
        sesskey,
        "core_course_get_enrolled_courses_by_timeline_classification",
        {"classification": "inprogress", "limit": 50, "offset": 0},
    )
    if isinstance(raw_courses, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return raw_courses

    courses = parse_moodle_courses(raw_courses)
    if isinstance(courses, ParseError):
        return courses

    raw_events = env.moodle_ajax(
        sesskey,
        "core_calendar_get_action_events_by_timesort",
        {"limitnum": 30},
    )
    if isinstance(raw_events, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return raw_events

    events = parse_moodle_events(raw_events)
    if isinstance(events, ParseError):
        return events

    grades_html = env.moodle_get("/grade/report/overview/index.php")
    if isinstance(grades_html, (AuthError, NetworkError, ParseError, MoodleUnavailableError)):
        return grades_html

    grades = parse_moodle_grades(grades_html)
    if isinstance(grades, ParseError):
        return grades

    return MoodleSnapshot(courses=courses, events=events, grades=grades)
