"""Deterministic provider routing using whole-word matching.

Substring matching sent prompts such as "capital of France" to the code provider
because "api" appears inside "capital". Terms are matched on word boundaries
instead, which keeps routing predictable.
"""

from __future__ import annotations

import re

CODE_TERMS = (
    "code",
    "python",
    "javascript",
    "typescript",
    "github",
    "bug",
    "api",
    "database",
    "sql",
    "function",
    "class",
    "stack trace",
    "برمجة",
    "كود",
    "بايثون",
    "جافاسكربت",
    "خطأ برمجي",
    "مستودع",
)

ANALYSIS_TERMS = (
    "analyze",
    "analyse",
    "compare",
    "reason",
    "plan",
    "strategy",
    "proof",
    "security",
    "architecture",
    "decision",
    "trade-off",
    "حلل",
    "حلّل",
    "قارن",
    "استنتج",
    "خطط",
    "استراتيجية",
    "أمان",
    "معمارية",
    "قرار",
)

CODE_PROVIDER = "openai"
ANALYSIS_PROVIDER = "claude"


def _compile(terms: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    return tuple(
        re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)
        for term in terms
    )


_CODE_PATTERNS = _compile(CODE_TERMS)
_ANALYSIS_PATTERNS = _compile(ANALYSIS_TERMS)


def _matches(message: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    return any(pattern.search(message) for pattern in patterns)


def route_provider(message: str, default: str = "openai") -> str:
    text = message or ""
    if _matches(text, _CODE_PATTERNS):
        return CODE_PROVIDER
    if _matches(text, _ANALYSIS_PATTERNS):
        return ANALYSIS_PROVIDER
    return (default or "openai").lower()
