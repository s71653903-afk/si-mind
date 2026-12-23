"""Extractive summarizer that runs without a provider."""

from __future__ import annotations

import re
from collections import Counter

from .base import SkillInputError, SkillResult

SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟।])\s+|\n+")
WORD_PATTERN = re.compile(r"[^\W\d_]{2,}", re.UNICODE)
STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "have", "will",
        "على", "في", "من", "عن", "إلى", "الى", "هذا", "هذه", "ذلك", "التي",
        "الذي", "كان", "كانت", "ثم", "أو", "او", "أن", "ان", "ما", "لا",
    }
)


def _words(text: str) -> list[str]:
    return [
        word
        for word in (match.group(0).casefold() for match in WORD_PATTERN.finditer(text))
        if word not in STOPWORDS
    ]


def summarize(text: str, max_sentences: int = 3) -> str:
    sentences = [part.strip() for part in SENTENCE_SPLIT.split(text) if part.strip()]
    if not sentences:
        return ""
    if len(sentences) <= max_sentences:
        return " ".join(sentences)
    frequencies = Counter(_words(text))
    if not frequencies:
        return " ".join(sentences[:max_sentences])
    scored = []
    for index, sentence in enumerate(sentences):
        words = _words(sentence)
        if not words:
            continue
        score = sum(frequencies[word] for word in words) / len(words)
        scored.append((score, index, sentence))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = sorted(scored[:max_sentences], key=lambda item: item[1])
    return " ".join(sentence for _, _, sentence in chosen)


class SummarySkill:
    name = "summarize"
    description = "تلخيص استخلاصي بلا مزوّد: يختار أهم الجمل حسب تكرار الكلمات."

    def run(self, payload: dict) -> SkillResult:
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            raise SkillInputError("الحقل text مطلوب ونص غير فارغ")
        raw_limit = payload.get("max_sentences", 3)
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError) as exc:
            raise SkillInputError("max_sentences يجب أن يكون عددًا صحيحًا") from exc
        limit = max(1, min(limit, 10))
        summary = summarize(text, limit)
        return SkillResult(True, summary, {"sentences": limit, "chars": len(summary)})
