"""Production wiring that constructs Env from platform adapters."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from uvv_cli.kernel.env import Env
from uvv_cli.kernel.errors import ConfigError, NotifyError, StorageError
from uvv_cli.kernel.ids import MoodleCourseId
from uvv_cli.kernel.sync import DiffEvent, FullSnapshot, MissingSnapshot
from uvv_cli.platform.clock import utc_now
from uvv_cli.platform.config import load_runtime_config
from uvv_cli.platform.http import build_http_adapters
from uvv_cli.platform.notify import dispatch_alerts
from uvv_cli.platform.storage import read_snapshot_file, write_snapshot_file


@dataclass(frozen=True, slots=True)
class WiredSession:
    """Production Env paired with its resource cleanup callback."""

    env: Env
    close: Callable[[], None]


def build_production_session(config_path: Path | None = None) -> WiredSession | ConfigError:
    """Load runtime config and assemble a production Env."""
    cfg = load_runtime_config(config_path)
    if isinstance(cfg, ConfigError):
        return cfg

    http = build_http_adapters(
        portal_base=cfg.portal_base_url,
        moodle_base=cfg.moodle_base_url,
        credentials=cfg.credentials,
        enrollment_id=cfg.enrollment_id,
    )
    snapshot_path = cfg.state_dir / "snapshot.json"

    def read_snapshot() -> FullSnapshot | MissingSnapshot | StorageError:
        return read_snapshot_file(snapshot_path)

    def write_snapshot(snapshot: FullSnapshot) -> str | StorageError:
        return write_snapshot_file(snapshot_path, snapshot)

    def send_alerts(events: tuple[DiffEvent, ...]) -> int | NotifyError:
        return dispatch_alerts(cfg.notify, events)

    def moodle_course_url(course_id: MoodleCourseId) -> str:
        return f"{cfg.moodle_base_url}/course/view.php?id={int(course_id)}"

    env = Env(
        portal_get=http.portal_get,
        portal_get_bytes=http.portal_get_bytes,
        portal_post_json=http.portal_post_json,
        portal_post_form=http.portal_post_form,
        moodle_establish=http.moodle_establish,
        moodle_ajax=http.moodle_ajax,
        moodle_get=http.moodle_get,
        download_file=http.download_file,
        read_snapshot=read_snapshot,
        write_snapshot=write_snapshot,
        send_alerts=send_alerts,
        now=utc_now,
        moodle_course_url=moodle_course_url,
    )
    return WiredSession(env=env, close=http.close)
