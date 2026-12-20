"""Unit tests for pure Moodle AJAX and HTML parsers."""

from conftest import SAMPLE_MOODLE_COURSE_HTML, SAMPLE_MOODLE_GRADES_HTML

from uvv_cli.features.moodle.core import (
    parse_moodle_course_page,
    parse_moodle_courses,
    parse_moodle_events,
    parse_moodle_grades,
)
from uvv_cli.kernel.errors import ParseError
from uvv_cli.kernel.ids import MoodleCourseId
from uvv_cli.kernel.moodle import DeadlineState


def test_parse_moodle_courses() -> None:
    payload = {
        "courses": [
            {
                "id": 917,
                "fullname": "Teoria da Computação",
                "shortname": "TC",
                "coursecategory": "2026/2",
                "progress": 60,
                "viewurl": "https://moodle.example/course/view.php?id=917",
            }
        ]
    }
    courses = parse_moodle_courses(payload)
    assert not isinstance(courses, ParseError)
    assert len(courses) == 1
    assert courses[0].course_id == MoodleCourseId(917)
    assert courses[0].progress == 60.0


def test_parse_moodle_events() -> None:
    payload = {
        "events": [
            {
                "id": 42,
                "activityname": "Quiz 1",
                "modulename": "quiz",
                "timesort": 1797000000,
                "overdue": True,
                "formattedtime": "<span>Ontem, 23:59</span>",
                "action": {"url": "https://moodle.example/mod/quiz/view.php?id=42"},
                "course": {"id": 917, "fullname": "Teoria da Computação"},
            }
        ]
    }
    events = parse_moodle_events(payload)
    assert not isinstance(events, ParseError)
    assert len(events) == 1
    assert events[0].deadline_state is DeadlineState.OVERDUE
    assert events[0].due_label == "Ontem, 23:59"


def test_parse_moodle_course_page_and_grades() -> None:
    content = parse_moodle_course_page(SAMPLE_MOODLE_COURSE_HTML, MoodleCourseId(917))
    assert not isinstance(content, ParseError)
    assert content.title == "Algoritmos"
    assert len(content.sections) == 1
    assert content.sections[0].activities[0].kind == "resource"

    grades = parse_moodle_grades(SAMPLE_MOODLE_GRADES_HTML)
    assert not isinstance(grades, ParseError)
    assert len(grades) == 1
    assert grades[0].grade == "9,50"
