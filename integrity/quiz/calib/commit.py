"""Commit-reveal for the private files (plan section 3).

Before use, only a salted SHA-256 of each private file is committed to the repo; the file and its 32-byte salt
stay in the private folder. At the reveal (Step 12) both are copied in, and anyone can check the hash. A salt
per file means no hash can be matched against a guessed file.
"""

from __future__ import annotations

import hashlib
import secrets
from pathlib import Path

from integrity.common import storage

SALTS = "salts.json"


class CommitError(ValueError):
    """A private file does not match its committed hash."""


def salted_sha256(salt_hex: str, data: bytes) -> str:
    return hashlib.sha256(bytes.fromhex(salt_hex) + data).hexdigest()


def commit(private_dir: Path, names: list[str]) -> dict[str, str]:
    """Give each named private file a fresh salt (kept in salts.json) and return {name: salted hash}.
    A file that already has a salt is refused: a commitment is made once."""
    salts_path = private_dir / SALTS
    salts = storage.read_json(salts_path) if salts_path.exists() else {}
    out = {}
    for name in names:
        if name in salts:
            raise CommitError(f"{name} is already committed")
        salts[name] = secrets.token_hex(32)
        out[name] = salted_sha256(salts[name], (private_dir / name).read_bytes())
    storage.atomic_write_json(salts_path, salts)
    return out


def verify(private_dir: Path, commitments: dict[str, str]) -> None:
    """Raise CommitError unless every committed private file still has its committed hash."""
    salts = storage.read_json(private_dir / SALTS)
    for name, expected in commitments.items():
        if name not in salts:
            raise CommitError(f"{name}: no salt in {SALTS}")
        if salted_sha256(salts[name], (private_dir / name).read_bytes()) != expected:
            raise CommitError(f"{name} has changed since it was committed")


def new_seed() -> str:
    return secrets.token_hex(16)
