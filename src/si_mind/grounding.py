"""Heuristic grounding check for numbers in a generated answer.

It cannot prove an answer is true. It flags numeric values in the answer that do
not appear in the supplied evidence, which is the most common shape of a
fabricated figure. Flags are reported, never silently deleted, so the caller can
decide whether to answer, ask, or refuse.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

NUMBER_PATTERN = re.compile(r"\d+(?:[.,:/\-]\d+)*%?")
NON_DIGIT = re.compile(r"\D")
DIGIT_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"
)
MAX_REPORTED = 5


def numbers(text: str) -> list[str]:
    return [match.group(0) for match in NUMBER_PATTERN.finditer(text or "")]


def digits(value: str) -> str:
    """Digits only, with Arabic-Indic and Persian forms folded to ASCII."""
    return NON_DIGIT.sub("", (value or "").translate(DIGIT_TRANSLATION))


_digits = digits


def _index(source: str) -> str:
    """Digit runs of one source joined by a separator, so runs never fuse."""
    return "|".join(
        digits for digits in (_digits(token) for token in numbers(source)) if digits
    )


@dataclass(frozen=True)
class GroundingReport:
    checked: tuple[str, ...]
    unsupported: tuple[str, ...]

    @property
    def grounded(self) -> bool:
        return not self.unsupported

    def as_dict(self) -> dict:
        return {
            "grounded": self.grounded,
            "checked": list(self.checked),
            "unsupported": list(self.unsupported),
        }

    def note(self) -> str:
        if self.grounded:
            return ""
        shown = "، ".join(self.unsupported[:MAX_REPORTED])
        return f"تنبيه استناد: هذه القيم لم أجد لها سندًا في المواد المتاحة: {shown}"


def check(answer: str, evidence: Iterable[str]) -> GroundingReport:
    sources = [item for item in evidence if isinstance(item, str) and item.strip()]
    index = "\n".join(_index(source) for source in sources)
    checked: list[str] = []
    unsupported: list[str] = []
    for token in numbers(answer):
        digits = _digits(token)
        if not digits or token in checked:
            continue
        checked.append(token)
        if digits not in index:
            unsupported.append(token)
    return GroundingReport(checked=tuple(checked), unsupported=tuple(unsupported))
