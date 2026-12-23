#!/usr/bin/env python3
"""End-to-end smoke test: boot the server in-process and call the real routes.

No provider key is needed: a fake generator stands in. The point is to prove the
HTTP surface still works after every push, not to test model quality.
"""

from __future__ import annotations

import http.client
import json
import tempfile
import threading
from pathlib import Path

from si_mind import store
from si_mind.config import Settings
from si_mind.server import create_server

TOKEN = "smoke-token-0123456789"


def _call(port: int, method: str, path: str, body: dict | None = None, token: bool = True):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {TOKEN}"
    connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
    response = connection.getresponse()
    raw = response.read()
    status = response.status
    connection.close()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = {}
    return status, payload


def main() -> int:
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, passed: bool, detail: str = "") -> None:
        checks.append((name, bool(passed), detail))

    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "smoke.db"
        store.init_db(database)
        settings = Settings(database_path=database, api_token=TOKEN, rate_limit_per_minute=200)

        def generator(provider, message, model=None, history=None, timeout=None):
            return {"response": "جواب تجريبي", "provider": provider}

        server = create_server(settings, generator=generator, address=("127.0.0.1", 0))
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, payload = _call(port, "GET", "/api/health", token=False)
            check("health", status == 200 and "version" in payload, str(status))

            status, _ = _call(port, "GET", "/api/conversations", token=False)
            check("auth required", status == 401, str(status))

            status, payload = _call(port, "POST", "/api/conversations", {})
            conversation = payload.get("id", "")
            check("new conversation", status == 201 and bool(conversation), str(status))

            status, payload = _call(
                port,
                "POST",
                "/api/chat",
                {"conversation_id": conversation, "message": "مرحبا"},
            )
            check("chat", status == 200 and bool(payload.get("response")), str(status))

            status, payload = _call(port, "POST", "/api/agent/plan", {"message": "لخص الكود"})
            check("agent plan", status == 200 and bool(payload.get("steps")), str(status))

            status, payload = _call(
                port, "POST", "/api/agent/exec", {"command": "echo smoke"}
            )
            check(
                "exec echo",
                status == 200 and payload.get("exit_code") == 0 and "smoke" in payload.get("stdout", ""),
                str(status),
            )

            status, payload = _call(port, "POST", "/api/agent/exec", {"command": "rm -rf /"})
            check("exec guard", status == 403 and payload.get("blocked") is True, str(status))

            status, payload = _call(port, "GET", "/api/audit")
            check("audit", status == 200 and bool(payload.get("entries")), str(status))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    failed = 0
    for name, passed, detail in checks:
        print(f"{'ok' if passed else 'FAIL'}\t{name}\t{detail}")
        failed += 0 if passed else 1
    print(f"{len(checks) - failed}/{len(checks)} checks passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
