"""Pure domain models for the UVV Moodle AVA (graduacao.ead.uvv.br)."""

from dataclasses import dataclass
from enum import Enum

from uvv_cli.kernel.ids import MoodleCourseId, MoodleEventId, MoodleModuleId


class DeadlineState(Enum):
    """Whether an upcoming Moodle action event is past due."""

    OVERDUE = "overdue"
    UPCOMING = "upcoming"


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
    """Upcoming or overdue assignment/quiz deadline from Moodle."""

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
class MoodleGradeRow:
    """Overview grade row from Moodle grade report."""

    course_name: str
    grade: str


@dataclass(frozen=True, slots=True)
class MoodleSnapshot:
    """Point-in-time snapshot of Moodle courses, deadlines, and overview grades."""

    courses: tuple[MoodleCourse, ...]
    events: tuple[MoodleActionEvent, ...]
    grades: tuple[MoodleGradeRow, ...]
