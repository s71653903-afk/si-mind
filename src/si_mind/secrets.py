"""Detection and redaction of credential-shaped strings.

The patterns intentionally cover a small set of well-known token shapes. They are
not a replacement for a dedicated secret scanner, but they keep the assistant's
own tools (and the repository CI) from echoing live credentials.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("anthropic_key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai_key", re.compile(r"sk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{16,}")),
    ("github_token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer_header", re.compile(r"(?i)authorization\s*:\s*bearer\s+[A-Za-z0-9._\-]{16,}")),
)


@dataclass(frozen=True)
class Finding:
    kind: str
    line: int
    column: int
    redacted: str


def redact(value: str) -> str:
    """Replace a matched value with a shape hint that never reveals it."""
    if len(value) <= 8:
        return "***"
    return f"{value[:3]}***{value[-2:]}"


def scan(text: str) -> list[Finding]:
    """Return findings with every matched secret already redacted."""
    findings: list[Finding] = []
    occupied: set[tuple[int, int]] = set()
    for kind, pattern in PATTERNS:
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            column = match.start() - (text.rfind("\n", 0, match.start()) + 1) + 1
            key = (line, column)
            if key in occupied:
                continue
            occupied.add(key)
            findings.append(
                Finding(
                    kind=kind,
                    line=line,
                    column=column,
                    redacted=redact(match.group(0)),
                )
            )
    findings.sort(key=lambda item: (item.line, item.column, item.kind))
    return findings


def contains_secret(text: str) -> bool:
    return bool(scan(text))
