"""Configuration and environment loading with explicit validation."""

from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

from . import __version__

ENV_KEY_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "::1"})


def load_env_file(path: Path) -> dict[str, str]:
    """Read a dotenv-style file into a dict without touching os.environ."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if ENV_KEY_PATTERN.match(key):
            values.setdefault(key, value)
    return values


def apply_env_file(path: Path, environ: dict[str, str] | None = None) -> None:
    """Populate os.environ from a dotenv file, never overriding real variables."""
    target = os.environ if environ is None else environ
    for key, value in load_env_file(path).items():
        target.setdefault(key, value)


def _as_int(env: dict[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8080
    database_path: Path = Path("si_mind.db")
    provider_timeout: int = 45
    default_provider: str = "openai"
    api_token: str = ""
    history_char_budget: int = 12000
    rate_limit_per_minute: int = 60
    max_body_bytes: int = 64 * 1024
    knowledge_max_documents: int = 200
    knowledge_max_chars: int = 40000
    allowed_hosts: tuple[str, ...] = ()
    autonomy_mode: str = "guarded"
    version: str = __version__

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        source = os.environ if env is None else env
        defaults = cls()
        raw_hosts = source.get("SI_ALLOWED_HOSTS", "").strip()
        allowed = tuple(
            item.strip().lower() for item in raw_hosts.split(",") if item.strip()
        )
        return replace(
            defaults,
            host=source.get("HOST", defaults.host),
            port=_as_int(source, "PORT", defaults.port),
            database_path=Path(source.get("SI_DATABASE_PATH", str(defaults.database_path))),
            provider_timeout=_as_int(source, "PROVIDER_TIMEOUT_SECONDS", defaults.provider_timeout),
            default_provider=source.get("DEFAULT_PROVIDER", defaults.default_provider).lower(),
            api_token=source.get("SI_API_TOKEN", "").strip(),
            history_char_budget=_as_int(source, "SI_HISTORY_CHAR_BUDGET", defaults.history_char_budget),
            rate_limit_per_minute=_as_int(source, "SI_RATE_LIMIT_PER_MINUTE", defaults.rate_limit_per_minute),
            max_body_bytes=_as_int(source, "SI_MAX_BODY_BYTES", defaults.max_body_bytes),
            knowledge_max_documents=_as_int(source, "SI_KNOWLEDGE_MAX_DOCUMENTS", defaults.knowledge_max_documents),
            knowledge_max_chars=_as_int(source, "SI_KNOWLEDGE_MAX_CHARS", defaults.knowledge_max_chars),
            allowed_hosts=allowed,
            autonomy_mode=source.get("SI_AUTONOMY", defaults.autonomy_mode).strip().lower()
            or defaults.autonomy_mode,
        )

    def host_is_loopback(self) -> bool:
        try:
            return ipaddress.ip_address(self.host).is_loopback
        except ValueError:
            return self.host.lower() in LOOPBACK_NAMES

    def validation_errors(self) -> list[str]:
        errors: list[str] = []
        if not 1 <= self.port <= 65535:
            errors.append("PORT must be between 1 and 65535")
        if self.provider_timeout < 1:
            errors.append("PROVIDER_TIMEOUT_SECONDS must be positive")
        if self.rate_limit_per_minute < 1:
            errors.append("SI_RATE_LIMIT_PER_MINUTE must be positive")
        if self.max_body_bytes < 1024:
            errors.append("SI_MAX_BODY_BYTES must be at least 1024")
        if self.knowledge_max_documents < 1:
            errors.append("SI_KNOWLEDGE_MAX_DOCUMENTS must be positive")
        if not self.host_is_loopback() and not self.api_token:
            errors.append(
                "SI_API_TOKEN is required when HOST is not a loopback address"
            )
        if self.autonomy_mode not in ("guarded", "unrestricted"):
            errors.append("SI_AUTONOMY must be guarded or unrestricted")
        if self.api_token and len(self.api_token) < 16:
            errors.append("SI_API_TOKEN must be at least 16 characters")
        return errors

    def require_valid(self) -> "Settings":
        errors = self.validation_errors()
        if errors:
            raise ValueError("; ".join(errors))
        return self
