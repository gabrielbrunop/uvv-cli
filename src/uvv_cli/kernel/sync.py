"""Pure domain models for full sync snapshots, diffs, and notifications."""

from dataclasses import dataclass
from enum import Enum

from uvv_cli.kernel.moodle import MoodleSnapshot
from uvv_cli.kernel.portal import PortalSnapshot


class MoodleScope(Enum):
    """Whether sync should also query the Moodle AVA."""

    INCLUDE = "include"
    SKIP = "skip"


class NotifyMode(Enum):
    """Whether sync should dispatch notifications for detected diffs."""

    SEND = "send"
    SKIP = "skip"


class OutputFormat(Enum):
    """Output rendering format for CLI commands."""

    TEXT = "text"
    JSON = "json"


class DiffCategory(Enum):
    """Kind of change detected between two UVV snapshots."""

    GRADE = "grade"
    ABSENCE = "absence"
    MESSAGE = "message"
    POST = "post"
    FINANCE = "finance"
    EXAM = "exam"
    MOODLE_EVENT = "moodle_event"
    MOODLE_GRADE = "moodle_grade"
    MOODLE_NOTIFICATION = "moodle_notification"


class DiffSeverity(Enum):
    """Urgency classification of a detected change."""

    HIGH = "high"
    NORMAL = "normal"


@dataclass(frozen=True, slots=True)
class DiffEvent:
    """Single meaningful change between a previous and current snapshot."""

    category: DiffCategory
    severity: DiffSeverity
    key: str
    title: str
    detail: str


@dataclass(frozen=True, slots=True)
class FullSnapshot:
    """Complete serialized state captured by one `uvv sync` run."""

    schema_version: int
    synced_at: str
    portal: PortalSnapshot
    moodle: MoodleSnapshot | None
    moodle_error: str | None = None


@dataclass(frozen=True, slots=True)
class MissingSnapshot:
    """Sentinel returned when no prior snapshot file exists on disk."""


@dataclass(frozen=True, slots=True)
class SyncOutcome:
    """Result returned by a completed sync flow."""

    snapshot: FullSnapshot
    diffs: tuple[DiffEvent, ...]
    notified_count: int
    notify_errors: tuple[str, ...]
    snapshot_path: str


@dataclass(frozen=True, slots=True)
class Credentials:
    """Student login credentials loaded from environment or user config."""

    matricula: str
    password: str


@dataclass(frozen=True, slots=True)
class NotifyTarget:
    """Destination for change alerts."""

    ntfy_url: str | None
    webhook_url: str | None


@dataclass(frozen=True, slots=True)
class DownloadedFile:
    """Result of saving a remote resource to disk."""

    url: str
    path: str
    size_bytes: int
    content_type: str
