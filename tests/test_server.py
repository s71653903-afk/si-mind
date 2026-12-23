import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from si_mind import providers, store
from si_mind.config import Settings
from si_mind.server import create_server

TOKEN = "t" * 24


class Recorder:
    def __init__(self):
        self.calls = []
        self.fail = False

    def __call__(self, provider, message, model=None, history=None, timeout=None):
        self.calls.append({"provider": provider, "message": message, "history": history})
        if self.fail:
            raise providers.ProviderError("فشل المزوّد", detail="INTERNAL-BODY-XYZ")
        return {"response": "إجابة تجريبية", "provider": provider}


class ServerHarness:
    def __init__(self, rate_limit=60, with_token=True):
        self.folder = tempfile.TemporaryDirectory()
        self.db = Path(self.folder.name) / "server.db"
        store.init_db(self.db)
        self.recorder = Recorder()
        self.token = TOKEN if with_token else ""
        settings = Settings(
            database_path=self.db,
            api_token=self.token,
            rate_limit_per_minute=rate_limit,
            knowledge_max_documents=5,
        )
        self.server = create_server(settings, generator=self.recorder, address=("127.0.0.1", 0))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.folder.cleanup()

    def request(self, method, path, body=None, auth=True, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        request_headers = {"Content-Type": "application/json"}
        if auth and self.token:
            request_headers["Authorization"] = f"Bearer {self.token}"
        request_headers.update(headers or {})
        payload = json.dumps(body) if body is not None else None
        connection.request(method, path, body=payload, headers=request_headers)
        response = connection.getresponse()
        raw = response.read()
        status = response.status
        response_headers = dict(response.getheaders())
        connection.close()
        return status, raw, response_headers

    def new_conversation(self):
        status, raw, _ = self.request("POST", "/api/conversations", {})
        assert status == 201, (status, raw)
        return json.loads(raw)["id"]


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.harness = ServerHarness()

    def tearDown(self):
        self.harness.close()

    def test_health_is_open_and_json(self):
        status, raw, headers = self.harness.request("GET", "/api/health", auth=False)
        self.assertEqual(status, 200)
        self.assertIn("version", json.loads(raw))
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_api_requires_token(self):
        status, raw, headers = self.harness.request("GET", "/api/conversations", auth=False)
        self.assertEqual(status, 401)
        self.assertIn("WWW-Authenticate", headers)
        self.assertIn("error", json.loads(raw))

    def test_foreign_host_is_rejected(self):
        status, raw, _ = self.harness.request(
            "GET", "/api/conversations", headers={"Host": "evil.example.com"}
        )
        self.assertEqual(status, 400)
        self.assertIn("المضيف", json.loads(raw)["error"])

    def test_health_rejects_foreign_host(self):
        status, _, _ = self.harness.request(
            "GET", "/api/health", auth=False, headers={"Host": "evil.example.com"}
        )
        self.assertEqual(status, 400)

    def test_static_ui_is_served_without_token(self):
        status, raw, headers = self.harness.request("GET", "/", auth=False)
        self.assertEqual(status, 200)
        self.assertIn(b"si-mind", raw)
        self.assertIn("Content-Security-Policy", headers)

    def test_chat_persists_and_records_provider(self):
        conversation = self.harness.new_conversation()
        status, raw, _ = self.harness.request(
            "POST",
            "/api/chat",
            {"conversation_id": conversation, "message": "حلل المعمارية"},
        )
        self.assertEqual(status, 200, raw)
        payload = json.loads(raw)
        self.assertEqual(payload["provider"], "claude")
        self.assertEqual(self.harness.recorder.calls[-1]["provider"], "claude")
        status, raw, _ = self.harness.request("GET", f"/api/conversations/{conversation}")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(raw)["messages"]), 2)

    def test_chat_rejects_unknown_provider(self):
        conversation = self.harness.new_conversation()
        status, _, _ = self.harness.request(
            "POST",
            "/api/chat",
            {"conversation_id": conversation, "message": "مرحبا", "provider": "nope"},
        )
        self.assertEqual(status, 400)

    def test_chat_rejects_bad_conversation_id(self):
        status, _, _ = self.harness.request(
            "POST", "/api/chat", {"conversation_id": "abc", "message": "مرحبا"}
        )
        self.assertEqual(status, 400)

    def test_chat_missing_conversation_is_404(self):
        status, _, _ = self.harness.request(
            "POST", "/api/chat", {"conversation_id": "0" * 8 + "-" + "0" * 27, "message": "مرحبا"}
        )
        self.assertEqual(status, 404)

    def test_provider_error_is_generic(self):
        conversation = self.harness.new_conversation()
        self.harness.recorder.fail = True
        status, raw, _ = self.harness.request(
            "POST", "/api/chat", {"conversation_id": conversation, "message": "مرحبا"}
        )
        self.assertEqual(status, 502)
        self.assertNotIn(b"INTERNAL-BODY-XYZ", raw)

    def test_knowledge_is_used_as_reference(self):
        self.harness.request(
            "POST",
            "/api/knowledge",
            {"title": "سياسة الإرجاع", "content": "يمكن الإرجاع خلال ثلاثين يومًا."},
        )
        conversation = self.harness.new_conversation()
        status, raw, _ = self.harness.request(
            "POST",
            "/api/chat",
            {"conversation_id": conversation, "message": "ما سياسة الإرجاع؟"},
        )
        self.assertEqual(status, 200, raw)
        payload = json.loads(raw)
        self.assertEqual([item["title"] for item in payload["knowledge_sources"]], ["سياسة الإرجاع"])
        self.assertIn("سياسة الإرجاع", self.harness.recorder.calls[-1]["message"])

    def test_knowledge_limit_returns_conflict(self):
        for index in range(5):
            status, _, _ = self.harness.request(
                "POST", "/api/knowledge", {"title": f"م{index}", "content": "نص"}
            )
            self.assertEqual(status, 201)
        status, _, _ = self.harness.request(
            "POST", "/api/knowledge", {"title": "زائد", "content": "نص"}
        )
        self.assertEqual(status, 409)

    def test_skill_endpoint_and_errors(self):
        status, raw, _ = self.harness.request(
            "POST", "/api/skills/summarize", {"text": "جملة أولى. جملة ثانية."}
        )
        self.assertEqual(status, 200)
        self.assertIn("output", json.loads(raw))
        status, _, _ = self.harness.request("POST", "/api/skills/summarize", {})
        self.assertEqual(status, 400)
        status, _, _ = self.harness.request("POST", "/api/skills/unknown", {})
        self.assertEqual(status, 404)

    def test_feedback_and_dataset_download(self):
        conversation = self.harness.new_conversation()
        self.harness.request(
            "POST", "/api/chat", {"conversation_id": conversation, "message": "سؤال"}
        )
        status, raw, _ = self.harness.request("GET", f"/api/conversations/{conversation}")
        assistant_id = json.loads(raw)["messages"][-1]["id"]
        status, _, _ = self.harness.request(
            "POST",
            "/api/feedback",
            {"conversation_id": conversation, "rating": 5, "message_id": assistant_id},
        )
        self.assertEqual(status, 201)
        status, raw, headers = self.harness.request("GET", "/api/training/dataset?min_rating=5")
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Record-Count"], "1")
        self.assertIn(b"messages", raw)

    def test_delete_conversation_then_404(self):
        conversation = self.harness.new_conversation()
        status, _, _ = self.harness.request("DELETE", f"/api/conversations/{conversation}")
        self.assertEqual(status, 200)
        status, _, _ = self.harness.request("GET", f"/api/conversations/{conversation}")
        self.assertEqual(status, 404)

    def test_unknown_route_is_404(self):
        status, _, _ = self.harness.request("GET", "/nope")
        self.assertEqual(status, 404)


class AgentSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.harness = ServerHarness()
        store.add_knowledge(
            self.harness.db, "تقرير المبيعات", "بلغت المبيعات 10000 ريال في ديسمبر."
        )

    def tearDown(self):
        self.harness.close()

    def test_plan_requires_token(self):
        status, _, _ = self.harness.request(
            "POST", "/api/agent/plan", {"message": "المبيعات"}, auth=False
        )
        self.assertEqual(status, 401)

    def test_plan_returns_steps_without_document_bodies(self):
        status, raw, _ = self.harness.request(
            "POST", "/api/agent/plan", {"message": "كم المبيعات؟"}
        )
        self.assertEqual(status, 200, raw)
        payload = json.loads(raw)
        self.assertTrue(payload["steps"])
        self.assertIn("تقرير المبيعات", str(payload["documents"]))
        self.assertNotIn("10000", raw.decode("utf-8"))

    def test_plan_rejects_empty_message(self):
        status, _, _ = self.harness.request("POST", "/api/agent/plan", {"message": " "})
        self.assertEqual(status, 400)

    def test_chat_reports_grounding(self):
        conversation = self.harness.new_conversation()
        status, raw, _ = self.harness.request(
            "POST", "/api/chat", {"conversation_id": conversation, "message": "مرحبا"}
        )
        self.assertEqual(status, 200, raw)
        self.assertIn("grounding", json.loads(raw))

    def test_autonomy_blocks_payment_and_writes_audit(self):
        status, raw, _ = self.harness.request(
            "POST",
            "/api/autonomy/check",
            {"name": "payment", "risk": "high", "reversible": False, "external": True},
        )
        self.assertEqual(status, 200, raw)
        payload = json.loads(raw)
        self.assertEqual(payload["decision"], "block")
        self.assertFalse(payload["allowed"])
        self.assertEqual(payload["mode"], "guarded")
        audits = store.list_audit(self.harness.db)
        self.assertEqual(audits[0]["action"], "payment")
        self.assertEqual(audits[0]["decision"], "block")

    def test_autonomy_rejects_bad_risk(self):
        status, _, _ = self.harness.request(
            "POST", "/api/autonomy/check", {"name": "read_file", "risk": "extreme"}
        )
        self.assertEqual(status, 400)


class ExecSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.harness = ServerHarness()

    def tearDown(self):
        self.harness.close()

    def test_exec_requires_token(self):
        status, _, _ = self.harness.request(
            "POST", "/api/agent/exec", {"command": "echo hi"}, auth=False
        )
        self.assertEqual(status, 401)

    def test_exec_runs_a_local_command(self):
        status, raw, _ = self.harness.request(
            "POST", "/api/agent/exec", {"command": "echo hi"}
        )
        self.assertEqual(status, 200, raw)
        payload = json.loads(raw)
        self.assertEqual(payload["exit_code"], 0)
        self.assertEqual(payload["stdout"].strip(), "hi")

    def test_exec_refuses_destructive_shape_in_guarded_mode(self):
        status, raw, _ = self.harness.request(
            "POST", "/api/agent/exec", {"command": "rm -rf /"}
        )
        self.assertEqual(status, 403, raw)
        self.assertTrue(json.loads(raw)["blocked"])

    def test_exec_dry_run_does_not_run(self):
        status, raw, _ = self.harness.request(
            "POST", "/api/agent/exec", {"command": "echo hi", "dry_run": True}
        )
        self.assertEqual(status, 200, raw)
        payload = json.loads(raw)
        self.assertTrue(payload["dry_run"])
        self.assertFalse(payload["blocked"])
        self.assertNotIn("stdout", payload)

    def test_exec_rejects_bad_timeout(self):
        status, _, _ = self.harness.request(
            "POST", "/api/agent/exec", {"command": "echo hi", "timeout": 500}
        )
        self.assertEqual(status, 400)

    def test_audit_endpoint_lists_decisions(self):
        self.harness.request("POST", "/api/agent/exec", {"command": "rm -rf /"})
        status, raw, _ = self.harness.request("GET", "/api/audit")
        self.assertEqual(status, 200, raw)
        entries = json.loads(raw)["entries"]
        self.assertTrue(entries)
        self.assertEqual(entries[0]["decision"], "block")

    def test_chat_consensus_returns_provider_list(self):
        conversation = self.harness.new_conversation()
        status, raw, _ = self.harness.request(
            "POST",
            "/api/chat",
            {"conversation_id": conversation, "message": "مرحبا", "consensus": True},
        )
        self.assertEqual(status, 200, raw)
        payload = json.loads(raw)
        self.assertIn("consensus", payload)
        self.assertEqual(payload["consensus"]["providers"], ["openai"])


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        self.harness = ServerHarness(rate_limit=2)

    def tearDown(self):
        self.harness.close()

    def test_chat_is_rate_limited(self):
        conversation = self.harness.new_conversation()
        body = {"conversation_id": conversation, "message": "مرحبا"}
        first, _, _ = self.harness.request("POST", "/api/chat", body)
        second, _, _ = self.harness.request("POST", "/api/chat", body)
        third, raw, headers = self.harness.request("POST", "/api/chat", body)
        self.assertEqual((first, second), (200, 200))
        self.assertEqual(third, 429)
        self.assertIn("Retry-After", headers)


class NoTokenTests(unittest.TestCase):
    def setUp(self):
        self.harness = ServerHarness(with_token=False)

    def tearDown(self):
        self.harness.close()

    def test_loopback_without_token_allows_api(self):
        status, raw, _ = self.harness.request("GET", "/api/conversations", auth=False)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), {"conversations": []})


if __name__ == "__main__":
    unittest.main()
