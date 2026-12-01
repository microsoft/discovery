"""Content identity shared by the host and a keyless, isolated numerical worker."""

from __future__ import annotations

import hashlib
from pathlib import Path

from .core.hashing import sha256_json


def code_sha() -> str:
    """Hash current source bytes without an mtime cache or machine-specific paths.

    Text line endings normalize to LF so a Windows-built wheel and its Linux
    counterpart share the same semantic source identity. The package is installed
    noneditable; wheels carry all the Python sources used here.
    """
    root = Path(__file__).resolve().parent
    return sha256_json({p.relative_to(root).as_posix(): hashlib.sha256(
        p.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
        for p in sorted(root.rglob("*.py"))})