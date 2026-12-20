"""Configuration and credential loader from env vars, files, or user config."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from uvv_cli.kernel.errors import ConfigError
from uvv_cli.kernel.sync import Credentials, NotifyTarget

DEFAULT_PORTAL_BASE = "https://aluno.uvv.br"
DEFAULT_MOODLE_BASE = "https://graduacao.ead.uvv.br"


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    """Resolved runtime settings for building the production Env."""

    credentials: Credentials
    state_dir: Path
    portal_base_url: str
    moodle_base_url: str
    notify: NotifyTarget
    enrollment_id: str | None


def _default_config_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "uvv-cli" / "config.toml"


def _default_state_dir() -> Path:
    env_dir = os.environ.get("UVV_STATE_DIR")
    if env_dir:
        return Path(env_dir)

    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "state"
    return base / "uvv-cli"


def _read_secret_file(path_str: str) -> str | ConfigError:
    path = Path(path_str)
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        return ConfigError(f"Could not read secret file {path}: {exc}")

    if not value:
        return ConfigError(f"Secret file {path} is empty")

    return value


def _read_toml_config(path: Path) -> dict[str, object] | ConfigError:
    if not path.exists():
        return {}

    try:
        raw = path.read_bytes()
        data = tomllib.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        return ConfigError(f"Could not parse config file {path}: {exc}")

    return data


def _resolve_value(
    env_name: str,
    file_env_name: str,
    toml_data: dict[str, object],
    toml_key: str,
) -> str | ConfigError | None:
    file_path = os.environ.get(file_env_name)
    if file_path:
        return _read_secret_file(file_path)

    direct = os.environ.get(env_name)
    if direct is not None and direct.strip():
        return direct.strip()

    from_toml = toml_data.get(toml_key)
    if isinstance(from_toml, str) and from_toml.strip():
        return from_toml.strip()

    return None


def load_runtime_config(config_path: Path | None = None) -> RuntimeConfig | ConfigError:
    """Load credentials, storage paths, and notification targets from env or config.toml."""
    resolved_cfg_path = config_path if config_path is not None else _default_config_path()
    toml_data = _read_toml_config(resolved_cfg_path)
    if isinstance(toml_data, ConfigError):
        return toml_data

    matricula = _resolve_value("UVV_MATRICULA", "UVV_MATRICULA_FILE", toml_data, "matricula")
    if isinstance(matricula, ConfigError):
        return matricula

    password = _resolve_value("UVV_PASSWORD", "UVV_PASSWORD_FILE", toml_data, "password")
    if isinstance(password, ConfigError):
        return password

    if matricula is None or password is None:
        return ConfigError(
            "Missing UVV credentials. Set UVV_MATRICULA and UVV_PASSWORD "
            "(or UVV_MATRICULA_FILE / UVV_PASSWORD_FILE, or ~/.config/uvv-cli/config.toml)."
        )

    ntfy_url = _resolve_value("UVV_NTFY_URL", "UVV_NTFY_URL_FILE", toml_data, "ntfy_url")
    if isinstance(ntfy_url, ConfigError):
        return ntfy_url

    webhook_url = _resolve_value(
        "UVV_WEBHOOK_URL",
        "UVV_WEBHOOK_URL_FILE",
        toml_data,
        "webhook_url",
    )
    if isinstance(webhook_url, ConfigError):
        return webhook_url

    state_override = _resolve_value("UVV_STATE_DIR", "UVV_STATE_DIR_FILE", toml_data, "state_dir")
    if isinstance(state_override, ConfigError):
        return state_override

    enrollment_id = _resolve_value(
        "UVV_ENROLLMENT_ID",
        "UVV_ENROLLMENT_ID_FILE",
        toml_data,
        "enrollment_id",
    )
    if isinstance(enrollment_id, ConfigError):
        return enrollment_id

    portal_base = str(toml_data.get("portal_base_url") or DEFAULT_PORTAL_BASE).rstrip("/")
    moodle_base = str(toml_data.get("moodle_base_url") or DEFAULT_MOODLE_BASE).rstrip("/")
    state_dir = Path(state_override) if state_override else _default_state_dir()

    return RuntimeConfig(
        credentials=Credentials(matricula=matricula, password=password),
        state_dir=state_dir,
        portal_base_url=portal_base,
        moodle_base_url=moodle_base,
        notify=NotifyTarget(ntfy_url=ntfy_url, webhook_url=webhook_url),
        enrollment_id=enrollment_id,
    )
