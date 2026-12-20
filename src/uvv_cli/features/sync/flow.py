"""Orchestration flow for full UVV sync, diffing, persistence, and notifications."""

from uvv_cli.features.moodle import fetch_moodle_snapshot
from uvv_cli.features.portal import fetch_portal_snapshot
from uvv_cli.features.sync.core import compute_diffs
from uvv_cli.kernel.env import Env
from uvv_cli.kernel.errors import (
    AuthError,
    MoodleUnavailableError,
    NetworkError,
    NotifyError,
    ParseError,
    PortalError,
    StorageError,
    describe_error,
)
from uvv_cli.kernel.moodle import MoodleSnapshot
from uvv_cli.kernel.portal import GradeRow, PortalHome
from uvv_cli.kernel.sync import (
    DiffEvent,
    FullSnapshot,
    MissingSnapshot,
    MoodleScope,
    NotifyMode,
    SyncOutcome,
)

SCHEMA_VERSION = 1


def _collect_moodle(
    env: Env,
    home: PortalHome,
    grades: tuple[GradeRow, ...],
    moodle_scope: MoodleScope,
) -> tuple[MoodleSnapshot | None, str | None]:
    match moodle_scope:
        case MoodleScope.INCLUDE:
            moodle_res = fetch_moodle_snapshot(env, home=home, grades=grades)
            if isinstance(
                moodle_res,
                (AuthError, NetworkError, ParseError, MoodleUnavailableError),
            ):
                return None, describe_error(moodle_res)
            return moodle_res, None
        case MoodleScope.SKIP:
            return None, None


def _dispatch_if_requested(
    env: Env,
    diffs: tuple[DiffEvent, ...],
    notify_mode: NotifyMode,
) -> tuple[int, tuple[str, ...]]:
    match notify_mode:
        case NotifyMode.SEND:
            if not diffs:
                return 0, ()
            notify_res = env.send_alerts(diffs)
            if isinstance(notify_res, NotifyError):
                return 0, (describe_error(notify_res),)
            return notify_res, ()
        case NotifyMode.SKIP:
            return 0, ()


def run_sync(
    env: Env,
    moodle_scope: MoodleScope = MoodleScope.INCLUDE,
    notify_mode: NotifyMode = NotifyMode.SEND,
) -> SyncOutcome | PortalError | StorageError:
    """Fetch portal and Moodle state, persist snapshot, compute diffs, and notify."""
    portal = fetch_portal_snapshot(env)
    if isinstance(portal, (AuthError, NetworkError, ParseError)):
        return portal

    moodle, moodle_error = _collect_moodle(env, portal.home, portal.grades, moodle_scope)

    current = FullSnapshot(
        schema_version=SCHEMA_VERSION,
        synced_at=env.now().isoformat(),
        portal=portal,
        moodle=moodle,
        moodle_error=moodle_error,
    )

    previous = env.read_snapshot()
    match previous:
        case FullSnapshot():
            diffs = compute_diffs(previous, current)
        case MissingSnapshot():
            diffs = ()
        case StorageError():
            return previous

    saved_path = env.write_snapshot(current)
    if isinstance(saved_path, StorageError):
        return saved_path

    notified_count, notify_errors = _dispatch_if_requested(env, diffs, notify_mode)

    return SyncOutcome(
        snapshot=current,
        diffs=diffs,
        notified_count=notified_count,
        notify_errors=notify_errors,
        snapshot_path=saved_path,
    )
