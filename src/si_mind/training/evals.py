"""A small offline evaluation harness.

This does not train a model. It measures whether a provider (or a rule set) still
answers a fixed set of prompts acceptably, so prompt and router changes can be
compared instead of guessed.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

DEFAULT_CASES = Path(__file__).with_name("cases.jsonl")


@dataclass(frozen=True)
class EvalCase:
    id: str
    prompt: str
    expect_contains: tuple[str, ...] = ()


def load_cases(path: Path | str = DEFAULT_CASES) -> list[EvalCase]:
    cases: list[EvalCase] = []
    for raw_line in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        raw = json.loads(line)
        cases.append(
            EvalCase(
                id=str(raw.get("id") or f"case-{len(cases) + 1}"),
                prompt=str(raw["prompt"]),
                expect_contains=tuple(str(item) for item in raw.get("expect_contains", ())),
            )
        )
    return cases


def evaluate(cases: list[EvalCase], responder: Callable[[str], str]) -> dict:
    results: list[dict] = []
    for case in cases:
        try:
            answer = responder(case.prompt) or ""
        except Exception as exc:  # noqa: BLE001 - a failing case must not stop the run
            results.append(
                {"id": case.id, "passed": False, "reason": f"error: {type(exc).__name__}"}
            )
            continue
        haystack = answer.casefold()
        missing = [
            needle for needle in case.expect_contains if needle.casefold() not in haystack
        ]
        results.append(
            {
                "id": case.id,
                "passed": not missing,
                "reason": "" if not missing else "missing: " + ", ".join(missing),
            }
        )
    passed = sum(1 for item in results if item["passed"])
    return {
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    from .. import providers

    parser = argparse.ArgumentParser(description="Run the si-mind evaluation cases")
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--provider", default=None, help="openai, claude, or github")
    parser.add_argument("--json", action="store_true", help="print the raw result object")
    args = parser.parse_args(argv)

    provider = (args.provider or "").lower() or None
    cases = load_cases(args.cases)

    def responder(prompt: str) -> str:
        target = provider or providers.configured_providers()[0]
        return providers.generate(target, prompt)

    report = evaluate(cases, responder)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for item in report["results"]:
            state = "نجح" if item["passed"] else "فشل"
            print(f"{state}\t{item['id']}\t{item['reason']}")
        print(f"\n{report['passed']}/{report['total']} نجحت")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
