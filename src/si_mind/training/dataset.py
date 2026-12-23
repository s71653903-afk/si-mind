"""Build train/validation splits from rated conversations.

This prepares data. It does not train anything, and nothing here contacts a
provider. Two guards keep the split honest: identical records are written once,
and every exchange that shares a user prompt lands in the same split, so the same
question cannot be memorised in training and scored in validation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .. import store


def _prompt_key(line: str) -> str:
    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        return line
    messages = record.get("messages") if isinstance(record, dict) else None
    for message in messages or ():
        if isinstance(message, dict) and message.get("role") == "user":
            return " ".join(str(message.get("content", "")).split()).casefold()
    return line


def _bucket(key: str) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:2], 16) % 100


def build(
    database: Path | str,
    destination: Path | str,
    min_rating: int | None = None,
    val_percent: int = 10,
    system_prompt: str | None = None,
) -> dict:
    target = Path(destination)
    target.mkdir(parents=True, exist_ok=True)
    scratch = target / ".all.jsonl"
    store.export_training_jsonl(
        database, scratch, min_rating=min_rating, system_prompt=system_prompt
    )
    raw_lines = [line for line in scratch.read_text(encoding="utf-8").splitlines() if line.strip()]
    scratch.unlink()

    lines: list[str] = []
    seen: set[str] = set()
    for line in raw_lines:
        if line in seen:
            continue
        seen.add(line)
        lines.append(line)

    percent = max(0, min(int(val_percent), 100))
    groups: dict[str, list[str]] = {}
    for line in lines:
        groups.setdefault(_prompt_key(line), []).append(line)

    train: list[str] = []
    validation: list[str] = []
    for key, members in groups.items():
        (validation if _bucket(key) < percent else train).extend(members)

    (target / "train.jsonl").write_text(
        "\n".join(train) + ("\n" if train else ""), encoding="utf-8"
    )
    (target / "val.jsonl").write_text(
        "\n".join(validation) + ("\n" if validation else ""), encoding="utf-8"
    )
    stats = {
        "total": len(lines),
        "train": len(train),
        "val": len(validation),
        "groups": len(groups),
        "duplicates_removed": len(raw_lines) - len(lines),
        "min_rating": min_rating,
        "val_percent": percent,
    }
    (target / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build train/val JSONL from a si-mind database")
    parser.add_argument("--db", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--min-rating", type=int, default=None)
    parser.add_argument("--val-percent", type=int, default=10)
    args = parser.parse_args(argv)
    stats = build(args.db, args.out, args.min_rating, args.val_percent)
    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
