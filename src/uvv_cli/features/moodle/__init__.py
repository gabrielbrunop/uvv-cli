"""Public API for the UVV Moodle AVA feature."""

from uvv_cli.features.moodle.flow import (
    fetch_moodle_activity,
    fetch_moodle_book,
    fetch_moodle_course_content,
    fetch_moodle_courses,
    fetch_moodle_events,
    fetch_moodle_grades,
    fetch_moodle_notifications,
    fetch_moodle_quiz_review,
    fetch_moodle_snapshot,
)

__all__ = [
    "fetch_moodle_activity",
    "fetch_moodle_book",
    "fetch_moodle_course_content",
    "fetch_moodle_courses",
    "fetch_moodle_events",
    "fetch_moodle_grades",
    "fetch_moodle_notifications",
    "fetch_moodle_quiz_review",
    "fetch_moodle_snapshot",
]
