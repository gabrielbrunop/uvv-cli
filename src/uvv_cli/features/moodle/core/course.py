"""Pure parsers for Moodle AJAX JSON payloads and course/grade HTML pages."""

import html as html_lib
import re
import unicodedata
from dataclasses import replace

import msgspec
from bs4 import BeautifulSoup

from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import (
    MoodleCourseId,
    MoodleEventId,
    MoodleModuleId,
    MoodleNotificationId,
)
from uvv_cli.kernel.moodle import (
    DeadlineState,
    MoodleActionEvent,
    MoodleActivity,
    MoodleCourse,
    MoodleCourseContent,
    MoodleGradeRow,
    MoodleNotification,
    MoodleSection,
    NotificationReadState,
)
from uvv_cli.kernel.portal import GradeRow

_WHITESPACE_RE = re.compile(r"\s+")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CLOSED_RESULTS = ("aprovad", "reprovad", "dispensad", "concluid")


class _RawCourse(msgspec.Struct, frozen=True):
    id: int
    fullname: str = ""
    shortname: str = ""
    coursecategory: str = ""
    progress: float | int | None = None
    viewurl: str = ""


class _RawCoursesResponse(msgspec.Struct, frozen=True):
    courses: list[_RawCourse] = []


class _RawEventCourse(msgspec.Struct, frozen=True):
    id: int | None = None
    fullname: str = ""


class _RawEventAction(msgspec.Struct, frozen=True):
    url: str = ""


class _RawEvent(msgspec.Struct, frozen=True):
    id: int
    name: str = ""
    activityname: str = ""
    modulename: str = ""
    timesort: int = 0
    timestart: int = 0
    overdue: bool = False
    formattedtime: str = ""
    url: str = ""
    viewurl: str = ""
    course: _RawEventCourse | None = None
    action: _RawEventAction | None = None


class _RawEventsResponse(msgspec.Struct, frozen=True):
    events: list[_RawEvent] = []


class _RawNotification(msgspec.Struct, frozen=True):
    id: int
    subject: str = ""
    smallmessage: str = ""
    text: str = ""
    timecreatedpretty: str = ""
    read: bool = False
    contexturl: str | None = None


class _RawNotificationsResponse(msgspec.Struct, frozen=True):
    notifications: list[_RawNotification] = []


class _RawStateSection(msgspec.Struct, frozen=True):
    id: int | str = ""
    number: int = 0
    title: str = ""
    cmlist: list[int | str] = []


class _RawStateCm(msgspec.Struct, frozen=True):
    id: int | str = ""
    module: str = ""
    name: str = ""
    url: str = ""


class _RawCourseState(msgspec.Struct, frozen=True):
    section: list[_RawStateSection] = []
    cm: list[_RawStateCm] = []


def _clean(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def _strip_html(text: str) -> str:
    return _clean(_HTML_TAG_RE.sub(" ", text))


def _normalize_name(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _clean(ascii_only).lower()


def _is_closed_result(result: str) -> bool:
    low = _normalize_name(result)
    return any(token in low for token in _CLOSED_RESULTS)


def reconcile_closed_courses(
    events: tuple[MoodleActionEvent, ...],
    grades: tuple[GradeRow, ...],
) -> tuple[MoodleActionEvent, ...]:
    """Mark Moodle events as CLOSED_COURSE when their subject is finalized in Boletim."""
    closed_subjects = {
        _normalize_name(row.subject) for row in grades if _is_closed_result(row.result)
    }
    if not closed_subjects:
        return events

    adjusted: list[MoodleActionEvent] = []
    for ev in events:
        if _normalize_name(ev.course_name) in closed_subjects:
            adjusted.append(replace(ev, deadline_state=DeadlineState.CLOSED_COURSE))
        else:
            adjusted.append(ev)

    return tuple(adjusted)


def parse_moodle_courses(data: object) -> tuple[MoodleCourse, ...] | ParseError:
    """Parse Moodle timeline courses AJAX payload into MoodleCourse records."""
    try:
        parsed = msgspec.convert(data, _RawCoursesResponse)
    except msgspec.ValidationError as exc:
        return ParseError(source="moodle.courses", message=f"Invalid courses payload: {exc}")

    return tuple(
        MoodleCourse(
            course_id=MoodleCourseId(course.id),
            fullname=_clean(course.fullname),
            shortname=_clean(course.shortname),
            category=_clean(course.coursecategory),
            progress=float(course.progress) if course.progress is not None else None,
            view_url=course.viewurl.strip(),
        )
        for course in parsed.courses
    )


def parse_moodle_events(data: object) -> tuple[MoodleActionEvent, ...] | ParseError:
    """Parse Moodle action events AJAX payload into MoodleActionEvent records."""
    try:
        parsed = msgspec.convert(data, _RawEventsResponse)
    except msgspec.ValidationError as exc:
        return ParseError(source="moodle.events", message=f"Invalid events payload: {exc}")

    events: list[MoodleActionEvent] = []
    for item in parsed.events:
        title = _clean(item.activityname or item.name)
        if not title:
            continue

        course_id = (
            MoodleCourseId(item.course.id)
            if item.course is not None and item.course.id is not None
            else None
        )
        course_name = _clean(item.course.fullname) if item.course is not None else ""
        action_url = item.action.url if item.action is not None else ""
        url = (action_url or item.url or item.viewurl).strip()
        state = DeadlineState.OVERDUE if item.overdue else DeadlineState.UPCOMING

        events.append(
            MoodleActionEvent(
                event_id=MoodleEventId(item.id),
                name=title,
                course_id=course_id,
                course_name=course_name,
                module_name=_clean(item.modulename),
                due_timestamp=item.timesort or item.timestart,
                due_label=_strip_html(item.formattedtime),
                deadline_state=state,
                url=url,
            )
        )

    return tuple(events)


def parse_moodle_notifications(data: object) -> tuple[MoodleNotification, ...] | ParseError:
    """Parse Moodle popup notifications AJAX payload into MoodleNotification records."""
    try:
        parsed = msgspec.convert(data, _RawNotificationsResponse)
    except msgspec.ValidationError as exc:
        return ParseError(
            source="moodle.notifications",
            message=f"Invalid notifications payload: {exc}",
        )

    notifications: list[MoodleNotification] = []
    for item in parsed.notifications:
        subject = _strip_html(item.subject)
        text = _strip_html(item.smallmessage or item.text)
        if not subject and not text:
            continue

        read_state = NotificationReadState.READ if item.read else NotificationReadState.UNREAD
        notifications.append(
            MoodleNotification(
                notification_id=MoodleNotificationId(item.id),
                subject=subject or text[:80],
                text=text,
                time_label=_clean(item.timecreatedpretty),
                read_state=read_state,
                url=(item.contexturl or "").strip(),
            )
        )

    return tuple(notifications)


def parse_moodle_course_page(
    html: str,
    course_id: MoodleCourseId,
) -> MoodleCourseContent | ParseError:
    """Parse a Moodle /course/view.php page into sections and downloadable activities."""
    if not html.strip():
        return ParseError(source=f"moodle.course.{course_id}", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    heading = soup.select_one("h1") or soup.select_one("title")
    title = (
        _clean(heading.get_text(" ", strip=True)) if heading is not None else f"Course {course_id}"
    )

    sections: list[MoodleSection] = []
    for section in soup.select("li.section, [data-for='section']"):
        sec_title_node = section.select_one(".sectionname, h3, h2")
        sec_title = (
            _clean(sec_title_node.get_text(" ", strip=True))
            if sec_title_node is not None
            else "Geral"
        )

        activities: list[MoodleActivity] = []
        for act in section.select("li.activity"):
            link = act.select_one("a[href]")
            if link is None:
                continue

            href = str(link.get("href") or "").strip()
            name = _clean(link.get_text(" ", strip=True))
            if not name or not href:
                continue

            raw_classes = act.get("class")
            classes: list[str] = raw_classes if isinstance(raw_classes, list) else []
            kind = next(
                (c.removeprefix("modtype_") for c in classes if c.startswith("modtype_")),
                "activity",
            )
            mod_id = str(act.get("id") or act.get("data-id") or href)
            activities.append(
                MoodleActivity(
                    module_id=MoodleModuleId(mod_id),
                    kind=kind,
                    name=name,
                    url=href,
                )
            )

        if sec_title or activities:
            sections.append(MoodleSection(title=sec_title or "Geral", activities=tuple(activities)))

    return MoodleCourseContent(
        course_id=course_id,
        title=title,
        sections=tuple(sections),
    )


def parse_moodle_course_state(
    data: object,
    course_id: MoodleCourseId,
    *,
    title: str = "",
) -> MoodleCourseContent | ParseError:
    """Parse Moodle core_courseformat_get_state JSON into full course sections and activities."""
    try:
        parsed = (
            msgspec.json.decode(data, type=_RawCourseState)
            if isinstance(data, str)
            else msgspec.convert(data, _RawCourseState)
        )
    except (msgspec.ValidationError, msgspec.DecodeError) as exc:
        return ParseError(source=f"moodle.course_state.{course_id}", message=str(exc))

    if not parsed.section or not parsed.cm:
        return ParseError(
            source=f"moodle.course_state.{course_id}",
            message="Course state payload contains no sections or activities.",
        )

    cm_by_id: dict[str, _RawStateCm] = {str(item.id): item for item in parsed.cm}
    sections: list[MoodleSection] = []
    for sec in sorted(parsed.section, key=lambda item: item.number):
        sec_title = _clean(html_lib.unescape(sec.title)) or "Geral"
        activities: list[MoodleActivity] = []
        for raw_cm_id in sec.cmlist:
            cm = cm_by_id.get(str(raw_cm_id))
            if cm is None:
                continue
            name = _clean(html_lib.unescape(cm.name))
            url = cm.url.strip()
            if not name or not url:
                continue
            activities.append(
                MoodleActivity(
                    module_id=MoodleModuleId(str(cm.id)),
                    kind=_clean(cm.module) or "activity",
                    name=name,
                    url=url,
                )
            )
        if activities or sec_title != "Geral":
            sections.append(MoodleSection(title=sec_title, activities=tuple(activities)))

    return MoodleCourseContent(
        course_id=course_id,
        title=title or f"Course {course_id}",
        sections=tuple(sections),
    )


def parse_moodle_grades(html: str) -> tuple[MoodleGradeRow, ...] | ParseError:
    """Parse /grade/report/overview/index.php into MoodleGradeRow records."""
    if not html.strip():
        return ParseError(source="moodle.grades", message="Empty HTML response.")

    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table#overview-grade")
    if table is None:
        return ()

    rows: list[MoodleGradeRow] = []
    for row in table.select("tbody tr"):
        cells = row.select("td")
        if len(cells) < 2:
            continue

        course_name = _clean(cells[0].get_text(" ", strip=True))
        grade = _clean(cells[1].get_text(" ", strip=True))
        if course_name:
            rows.append(MoodleGradeRow(course_name=course_name, grade=grade))

    return tuple(rows)
