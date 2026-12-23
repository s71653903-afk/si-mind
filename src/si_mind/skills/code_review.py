"""Deterministic review heuristics for small code snippets."""

from __future__ import annotations

import re

from .. import secrets
from .base import SkillInputError, SkillResult

DANGEROUS_CALLS = re.compile(r"(?<![\w.])(eval|exec)\s*\(")
SHELL_TRUE = re.compile(r"shell\s*=\s*True")
BARE_EXCEPT = re.compile(r"except\s*:")
MARKERS = re.compile(r"(TODO|FIXME|XXX|HACK)")


class CodeReviewSkill:
    name = "code_review"
    description = "فحص سريع لقطعة كود: أسرار مكتوبة، eval/exec، shell=True، except عارية، وعلامات مؤجلة."

    def run(self, payload: dict) -> SkillResult:
        code = payload.get("code")
        if not isinstance(code, str) or not code.strip():
            raise SkillInputError("الحقل code مطلوب ونص غير فارغ")
        findings: list[dict] = []
        for number, line in enumerate(code.splitlines(), start=1):
            if DANGEROUS_CALLS.search(line):
                findings.append(
                    {"line": number, "kind": "dangerous_call", "message": "استدعاء eval/exec ينفّذ نصًا ككود"}
                )
            if SHELL_TRUE.search(line):
                findings.append(
                    {"line": number, "kind": "shell_true", "message": "shell=True يفتح باب حقن الأوامر"}
                )
            if BARE_EXCEPT.search(line):
                findings.append(
                    {"line": number, "kind": "bare_except", "message": "except بلا نوع يخفي الأخطاء الحقيقية"}
                )
            marker = MARKERS.search(line)
            if marker:
                findings.append(
                    {"line": number, "kind": "marker", "message": f"علامة {marker.group(1)} لم تُعالج"}
                )
        for finding in secrets.scan(code):
            findings.append(
                {
                    "line": finding.line,
                    "kind": "secret",
                    "message": f"سر محتمل ({finding.kind}) بقيمة محجوبة {finding.redacted}",
                }
            )
        findings.sort(key=lambda item: (item["line"], item["kind"]))
        if not findings:
            return SkillResult(True, "لم أجد ملاحظات بهذه القواعد.", {"findings": []})
        lines = [
            f"سطر {item['line']}: {item['message']}" for item in findings
        ]
        return SkillResult(
            True,
            "\n".join(lines),
            {"findings": findings, "count": len(findings)},
        )
