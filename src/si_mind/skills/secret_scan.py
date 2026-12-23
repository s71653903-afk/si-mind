"""Surface credential-shaped strings without ever echoing them."""

from __future__ import annotations

from .. import secrets
from .base import SkillInputError, SkillResult


class SecretScanSkill:
    name = "secret_scan"
    description = "كشف المفاتيح والرموز في نص، مع حجب القيم وعدم إظهارها."

    def run(self, payload: dict) -> SkillResult:
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            raise SkillInputError("الحقل text مطلوب ونص غير فارغ")
        findings = secrets.scan(text)
        if not findings:
            return SkillResult(True, "لا توجد أسرار بهذه الأنماط.", {"findings": []})
        lines = [
            f"سطر {item.line} عمود {item.column}: {item.kind} ({item.redacted})"
            for item in findings
        ]
        return SkillResult(
            True,
            "\n".join(lines),
            {
                "findings": [
                    {"line": item.line, "column": item.column, "kind": item.kind, "redacted": item.redacted}
                    for item in findings
                ]
            },
        )
