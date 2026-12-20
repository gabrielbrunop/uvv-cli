"""Frozen I/O environment record passed into every feature flow."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from uvv_cli.kernel.errors import (
    MoodleError,
    NotifyError,
    PortalError,
    StorageError,
)
from uvv_cli.kernel.ids import MoodleCourseId, MoodleToken
from uvv_cli.kernel.moodle import MoodleSession
from uvv_cli.kernel.sync import DiffEvent, DownloadedFile, FullSnapshot, MissingSnapshot


@dataclass(frozen=True, slots=True)
class Env:
    """Explicit bundle of I/O capabilities required by feature flows."""

    portal_get: Callable[[str, dict[str, str] | None], str | PortalError]
    portal_get_bytes: Callable[[str, dict[str, str] | None], bytes | PortalError]
    portal_post_json: Callable[[str, dict[str, object]], str | PortalError]
    portal_post_form: Callable[[str, dict[str, str]], str | PortalError]
    moodle_establish: Callable[[MoodleToken, str], MoodleSession | MoodleError]
    moodle_ajax: Callable[[str, str, dict[str, object]], object | MoodleError]
    moodle_get: Callable[[str], str | MoodleError]
    download_file: Callable[[str, str], DownloadedFile | PortalError | StorageError]
    read_snapshot: Callable[[], FullSnapshot | MissingSnapshot | StorageError]
    write_snapshot: Callable[[FullSnapshot], str | StorageError]
    send_alerts: Callable[[tuple[DiffEvent, ...]], int | NotifyError]
    now: Callable[[], datetime]
    moodle_course_url: Callable[[MoodleCourseId], str]
