"""Pure domain models for the UVV Moodle AVA (graduacao.ead.uvv.br)."""

from dataclasses import dataclass
from enum import Enum

from uvv_cli.kernel.ids import (
    MoodleCourseId,
    MoodleEventId,
    MoodleModuleId,
    MoodleNotificationId,
)


class DeadlineState(Enum):
    """Status of a Moodle action event, accounting for already-closed courses."""

    OVERDUE = "overdue"
    UPCOMING = "upcoming"
    CLOSED_COURSE = "closed_course"


class NotificationReadState(Enum):
    """Read status of a Moodle popup notification."""

    UNREAD = "unread"
    READ = "read"


class SelectionState(Enum):
    """Whether a quiz answer option was chosen by the student in a past attempt."""

    SELECTED = "selected"
    UNSELECTED = "unselected"


@dataclass(frozen=True, slots=True)
class MoodleSession:
    """Authenticated Moodle web session parameters extracted after SSO."""

    sesskey: str
    user_id: int


@dataclass(frozen=True, slots=True)
class MoodleCourse:
    """Enrolled course returned by Moodle timeline AJAX."""

    course_id: MoodleCourseId
    fullname: str
    shortname: str
    category: str
    progress: float | None
    view_url: str


@dataclass(frozen=True, slots=True)
class MoodleActionEvent:
    """Upcoming, overdue, or closed-course assignment/quiz deadline from Moodle."""

    event_id: MoodleEventId
    name: str
    course_id: MoodleCourseId | None
    course_name: str
    module_name: str
    due_timestamp: int
    due_label: str
    deadline_state: DeadlineState
    url: str


@dataclass(frozen=True, slots=True)
class MoodleNotification:
    """Popup notification from Moodle (grades, teacher feedback, announcements)."""

    notification_id: MoodleNotificationId
    subject: str
    text: str
    time_label: str
    read_state: NotificationReadState
    url: str


@dataclass(frozen=True, slots=True)
class MoodleActivity:
    """Single resource, assignment, forum, or quiz inside a Moodle section."""

    module_id: MoodleModuleId
    kind: str
    name: str
    url: str


@dataclass(frozen=True, slots=True)
class MoodleSection:
    """Course section grouping Moodle activities and resources."""

    title: str
    activities: tuple[MoodleActivity, ...]


@dataclass(frozen=True, slots=True)
class MoodleCourseContent:
    """Parsed content of a single Moodle course page."""

    course_id: MoodleCourseId
    title: str
    sections: tuple[MoodleSection, ...]


@dataclass(frozen=True, slots=True)
class MoodleAttachment:
    """Downloadable file attached to a Moodle assignment, folder, or feedback."""

    name: str
    url: str
    area: str


@dataclass(frozen=True, slots=True)
class MoodleActivityDetail:
    """Detailed view of a Moodle activity (assignment, quiz intro, page, folder, forum)."""

    url: str
    kind: str
    title: str
    dates: tuple[str, ...]
    body_markdown: str
    attachments: tuple[MoodleAttachment, ...]
    status_rows: tuple[tuple[str, str], ...]
    quiz_info: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MoodleQuizChoice:
    """Single answer option inside a finished Moodle quiz review question."""

    text: str
    selection: SelectionState
    verdict: str = ""


@dataclass(frozen=True, slots=True)
class MoodleQuizQuestionReview:
    """One graded question inside a finished Moodle quiz review (read-only study aid)."""

    number: str
    kind: str
    state: str
    grade: str
    prompt_markdown: str
    choices: tuple[MoodleQuizChoice, ...]
    feedback_markdown: str
    image_urls: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MoodleQuizReview:
    """Full read-only review of a completed Moodle quiz attempt."""

    url: str
    title: str
    summary_rows: tuple[tuple[str, str], ...]
    questions: tuple[MoodleQuizQuestionReview, ...]


@dataclass(frozen=True, slots=True)
class MoodleBookChapter:
    """Single chapter extracted from a Moodle course book (apostila)."""

    title: str
    body_markdown: str


@dataclass(frozen=True, slots=True)
class MoodleBook:
    """Complete multi-chapter Moodle course book converted to Markdown."""

    url: str
    title: str
    chapters: tuple[MoodleBookChapter, ...]


@dataclass(frozen=True, slots=True)
class MoodleGradeRow:
    """Overview grade row from Moodle grade report."""

    course_name: str
    grade: str


@dataclass(frozen=True, slots=True)
class MoodleSnapshot:
    """Point-in-time snapshot of Moodle courses, deadlines, grades, and notifications."""

    courses: tuple[MoodleCourse, ...]
    events: tuple[MoodleActionEvent, ...]
    grades: tuple[MoodleGradeRow, ...]
    notifications: tuple[MoodleNotification, ...] = ()
