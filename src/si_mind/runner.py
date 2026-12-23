"""Run a local command and bring back its output.

This is the part that acts instead of talking. In ``guarded`` mode a short list
of destructive command shapes is refused before anything starts; in
``unrestricted`` mode nothing is refused. The list is a seatbelt, not a sandbox:
it cannot see through aliases, scripts, or encodings, and it never makes a
command safe. Run this where you accept what the command can do.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from . import store

GUARDED_DENY = (
    "rm -rf /",
    "mkfs",
    "dd if=",
    "shutdown",
    "reboot",
    ":(){",
    "> /dev/sda",
    "chmod -R 777 /",
)

MAX_COMMAND_CHARS = 4000


def _normalize(command: str) -> str:
    return " ".join(command.split()).casefold()


def blocked_by_guard(command: str, mode: str = "guarded") -> bool:
    if mode == "unrestricted":
        return False
    if mode != "guarded":
        raise ValueError(f"وضع استقلالية غير معروف: {mode}")
    folded = _normalize(command)
    return any(pattern in folded for pattern in GUARDED_DENY)


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def run_command(
    command: str,
    cwd: Path | str | None = None,
    timeout: float = 10.0,
    max_output: int = 4000,
    mode: str = "guarded",
    audit_path: Path | str | None = None,
) -> dict:
    if not isinstance(command, str) or not command.strip():
        raise ValueError("الأمر مطلوب")
    command = command.strip()
    if len(command) > MAX_COMMAND_CHARS:
        raise ValueError("الأمر أطول من المسموح")

    if blocked_by_guard(command, mode):
        if audit_path is not None:
            store.record_audit(
                audit_path, f"exec:{command[:80]}", "block", "high", "نمط أمر ممنوع في الوضع المحروس"
            )
        return {
            "status": "blocked",
            "blocked": True,
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "duration_seconds": 0.0,
        }

    started = time.monotonic()
    status = "finished"
    exit_code: int | None
    try:
        completed = subprocess.run(
            command,
            shell=True,
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        exit_code = completed.returncode
        stdout, stderr = completed.stdout, completed.stderr
    except subprocess.TimeoutExpired as exc:
        status = "timeout"
        exit_code = None
        stdout, stderr = exc.stdout, exc.stderr
    duration = round(time.monotonic() - started, 3)

    stdout = _text(stdout)[:max_output]
    stderr = _text(stderr)[:max_output]
    if audit_path is not None:
        store.record_audit(
            audit_path,
            f"exec:{command[:80]}",
            "auto",
            "medium",
            f"status={status} exit={exit_code}",
        )
    return {
        "status": status,
        "blocked": False,
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
        "duration_seconds": duration,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Run one local command through si-mind policy")
    parser.add_argument("command")
    parser.add_argument("--mode", default="guarded", choices=("guarded", "unrestricted"))
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--cwd", default=None)
    parser.add_argument("--audit-db", default=None)
    args = parser.parse_args(argv)
    result = run_command(
        args.command,
        cwd=args.cwd,
        timeout=args.timeout,
        mode=args.mode,
        audit_path=args.audit_db,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["blocked"]:
        return 2
    return result["exit_code"] if isinstance(result["exit_code"], int) else 1


if __name__ == "__main__":
    raise SystemExit(main())
