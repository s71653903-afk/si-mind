"""Skill contract shared by every built-in skill."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class SkillInputError(ValueError):
    """Raised when a skill payload is missing something it needs."""


@dataclass(frozen=True)
class SkillResult:
    ok: bool
    output: str
    data: dict = field(default_factory=dict)


class Skill(Protocol):
    name: str
    description: str

    def run(self, payload: dict) -> SkillResult: ...


def require_text(payload: dict, key: str = "text") -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SkillInputError(f"الحقل {key} مطلوب ونص غير فارغ")
    return value
