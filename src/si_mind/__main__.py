"""Entry point: python -m si_mind"""

from __future__ import annotations

import sys
from pathlib import Path

from .config import Settings, apply_env_file
from .server import run


def main() -> int:
    apply_env_file(Path(".env"))
    try:
        settings = Settings.from_env().require_valid()
    except ValueError as exc:
        print(f"إعدادات غير صالحة: {exc}", file=sys.stderr)
        return 2
    run(settings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
