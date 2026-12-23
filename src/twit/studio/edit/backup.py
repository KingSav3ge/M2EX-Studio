"""Backups that are read back: a copy counts only when its hash is the original's.

Used by TWIT's saves (twit.save), the map editor's (edit/save.py) and the last good start (twit.goodcopy). Standard library only, so the
browser edition can carry it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from typing import Optional


class BackupError(Exception):
    """A backup that is missing or isn't what it should be. The text is for the user."""


def sha_of(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(1 << 20):
            h.update(part)
    return h.hexdigest()


def copy(src: Path, dest: Path, rel: str) -> str:
    """Copies src to dest and reads the copy back. The hash both have."""
    try:
        want = sha_of(src)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        got = sha_of(dest)
    except OSError as e:
        raise BackupError(f"The backup of {rel} couldn't be made ({e.strerror or e}).") from e
    if got != want:
        raise BackupError(f"The backup of {rel} isn't the same as the file. Is the disk full, or does another program use the file?")
    return want


def record(path: Path, entry: dict) -> None:
    """Writes a save's record and reads it back: without it the save couldn't be undone."""
    text = json.dumps(entry, indent=1)
    try:
        path.write_text(text, encoding="utf-8")
        got = path.read_text(encoding="utf-8")
    except OSError as e:
        raise BackupError(f"The save's record couldn't be written ({e.strerror or e}).") from e
    if got != text:
        raise BackupError("The save's record didn't come out right on the disk.")


def read(path: Path, rel: str, sha: Optional[str]) -> bytes:
    """A backup's bytes, checked against the hash noted when it was made (older saves noted none)."""
    try:
        data = path.read_bytes()
    except OSError as e:
        raise BackupError(f"The backup of {rel} can't be read ({e.strerror or e}).") from e
    if sha and hashlib.sha256(data).hexdigest() != sha:
        raise BackupError(f"The backup of {rel} was changed or damaged since that save.")
    return data
