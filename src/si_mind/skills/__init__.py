"""Built-in skill registry.

Skills are pure functions over a JSON payload: no network, no database access,
and no secrets in their output. Register a new skill by adding it to BUILTIN.
"""

from __future__ import annotations

from .base import SkillInputError, SkillResult
from .code_review import CodeReviewSkill
from .secret_scan import SecretScanSkill
from .summarize import SummarySkill

BUILTIN = (CodeReviewSkill(), SecretScanSkill(), SummarySkill())

REGISTRY = {skill.name: skill for skill in BUILTIN}


def list_skills() -> list[dict]:
    return [
        {"name": skill.name, "description": skill.description}
        for skill in BUILTIN
    ]


def get_skill(name: str):
    return REGISTRY.get(name)


__all__ = [
    "SkillInputError",
    "SkillResult",
    "list_skills",
    "get_skill",
    "REGISTRY",
]
