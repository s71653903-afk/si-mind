import tempfile
import unittest
from pathlib import Path

from si_mind import runner, store


class GuardTests(unittest.TestCase):
    def test_guarded_blocks_destructive_shape(self):
        self.assertTrue(runner.blocked_by_guard("rm -rf / --no-preserve-root"))

    def test_guarded_allows_ordinary_command(self):
        self.assertFalse(runner.blocked_by_guard("echo hello"))

    def test_unrestricted_blocks_nothing(self):
        self.assertFalse(runner.blocked_by_guard("rm -rf /", mode="unrestricted"))

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            runner.blocked_by_guard("echo hi", mode="nope")


class RunCommandTests(unittest.TestCase):
    def test_echo_returns_output_and_zero(self):
        result = runner.run_command("echo hi")
        self.assertEqual(result["status"], "finished")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["stdout"].strip(), "hi")

    def test_failure_exit_code_is_kept(self):
        result = runner.run_command("exit 3")
        self.assertEqual(result["exit_code"], 3)

    def test_timeout_is_reported(self):
        result = runner.run_command("sleep 5", timeout=0.2)
        self.assertEqual(result["status"], "timeout")
        self.assertIsNone(result["exit_code"])

    def test_blocked_command_never_runs(self):
        marker = Path(tempfile.mkdtemp()) / "should-not-exist"
        result = runner.run_command(f"touch {marker} # rm -rf /")
        self.assertTrue(result["blocked"])
        self.assertFalse(marker.exists())

    def test_empty_command_is_rejected(self):
        with self.assertRaises(ValueError):
            runner.run_command("   ")

    def test_output_is_truncated(self):
        result = runner.run_command("printf 'x%.0s' $(seq 1 500)", max_output=10)
        self.assertEqual(len(result["stdout"]), 10)

    def test_decisions_are_audited(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "audit.db"
            store.init_db(db)
            runner.run_command("echo hi", audit_path=db)
            runner.run_command("rm -rf /", audit_path=db)
            decisions = [row["decision"] for row in store.list_audit(db)]
            self.assertIn("auto", decisions)
            self.assertIn("block", decisions)


if __name__ == "__main__":
    unittest.main()
