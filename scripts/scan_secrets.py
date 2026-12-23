#!/usr/bin/env python3
"""Fail when a credential-shaped string is found in the working tree.

Usage: python scripts/scan_secrets.py [path ...]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from si_mind import secrets  # noqa: E402

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".db", ".sqlite3", ".pyc", ".woff", ".woff2"}


def iter_files(root: Path):
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        yield path


def main(argv: list[str] | None = None) -> int:
    targets = [Path(item) for item in (argv if argv is not None else sys.argv[1:])] or [Path(".")]
    findings = 0
    for target in targets:
        for path in iter_files(target):
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for finding in secrets.scan(text):
                print(f"{path}:{finding.line}:{finding.column}: {finding.kind} {finding.redacted}")
                findings += 1
    if findings:
        print(f"{findings} possible secret(s) found")
        return 1
    print("no seeded secrets found")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
