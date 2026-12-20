"""Typed failure variants returned as values across all layers."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ConfigError:
    """Missing or malformed user configuration or credentials."""

    message: str


@dataclass(frozen=True, slots=True)
class AuthError:
    """Authentication against the UVV portal or Moodle failed."""

    message: str


@dataclass(frozen=True, slots=True)
class NetworkError:
    """HTTP transport failure or unexpected server status."""

    url: str
    status: int | None
    message: str


@dataclass(frozen=True, slots=True)
class ParseError:
    """Unexpected HTML or JSON payload from an upstream endpoint."""

    source: str
    message: str


@dataclass(frozen=True, slots=True)
class MoodleUnavailableError:
    """No Moodle SSO link was available for the current student session."""

    message: str


@dataclass(frozen=True, slots=True)
class StorageError:
    """Local filesystem read or write error."""

    path: str
    message: str


@dataclass(frozen=True, slots=True)
class NotifyError:
    """Delivery failure when dispatching a notification."""

    target: str
    message: str


PortalError = AuthError | NetworkError | ParseError
MoodleError = AuthError | NetworkError | ParseError | MoodleUnavailableError
AppError = ConfigError | PortalError | MoodleError | StorageError | NotifyError


def describe_error(err: AppError) -> str:
    """Render any application error variant as a single human-readable line."""
    match err:
        case ConfigError(message=msg):
            return f"Configuration error: {msg}"
        case AuthError(message=msg):
            return f"Authentication error: {msg}"
        case NetworkError(url=url, status=status, message=msg):
            code = f" (HTTP {status})" if status is not None else ""
            return f"Network error for {url}{code}: {msg}"
        case ParseError(source=source, message=msg):
            return f"Parse error in {source}: {msg}"
        case MoodleUnavailableError(message=msg):
            return f"Moodle unavailable: {msg}"
        case StorageError(path=path, message=msg):
            return f"Storage error at {path}: {msg}"
        case NotifyError(target=target, message=msg):
            return f"Notification error for {target}: {msg}"
