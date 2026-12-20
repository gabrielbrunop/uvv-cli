"""Atomic JSON snapshot persistence using msgspec."""

import os
import tempfile
from pathlib import Path

import msgspec

from uvv_cli.kernel.errors import StorageError
from uvv_cli.kernel.sync import FullSnapshot, MissingSnapshot

_ENCODER = msgspec.json.Encoder()
_DECODER = msgspec.json.Decoder(FullSnapshot)


def read_snapshot_file(path: Path) -> FullSnapshot | MissingSnapshot | StorageError:
    """Read and decode a previously persisted FullSnapshot JSON file."""
    if not path.exists():
        return MissingSnapshot()

    try:
        raw = path.read_bytes()
    except OSError as exc:
        return StorageError(path=str(path), message=f"Failed to read snapshot: {exc}")

    try:
        return _DECODER.decode(raw)
    except msgspec.DecodeError as exc:
        return StorageError(path=str(path), message=f"Corrupt snapshot JSON: {exc}")


def write_snapshot_file(path: Path, snapshot: FullSnapshot) -> str | StorageError:
    """Atomically serialize and write a FullSnapshot to disk."""
    encoded = msgspec.json.format(_ENCODER.encode(snapshot), indent=2) + b"\n"

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(encoded)
            tmp_path = Path(tmp.name)
        os.chmod(tmp_path, 0o644)
        tmp_path.replace(path)
    except OSError as exc:
        return StorageError(path=str(path), message=f"Failed to write snapshot: {exc}")

    return str(path)
