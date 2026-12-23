import unittest

from si_mind import autonomy


class DecideTests(unittest.TestCase):
    def test_local_read_runs_alone(self):
        decision = autonomy.decide(autonomy.Action("read_file"))
        self.assertEqual(decision.decision, autonomy.AUTO)

    def test_external_write_needs_confirmation(self):
        decision = autonomy.decide(autonomy.Action("send_email", external=True))
        self.assertEqual(decision.decision, autonomy.CONFIRM)

    def test_payment_is_blocked(self):
        decision = autonomy.decide(autonomy.Action("payment", risk="high", external=True))
        self.assertEqual(decision.decision, autonomy.BLOCK)
        self.assertFalse(decision.allowed)

    def test_blocked_action_stays_blocked_when_confirmed(self):
        allowed, decision = autonomy.authorize(
            autonomy.Action("delete_repository", reversible=False), confirmed=True
        )
        self.assertFalse(allowed)
        self.assertEqual(decision.decision, autonomy.BLOCK)

    def test_confirmed_external_action_is_allowed(self):
        allowed, decision = autonomy.authorize(
            autonomy.Action("send_email", external=True), confirmed=True
        )
        self.assertTrue(allowed)
        self.assertEqual(decision.decision, autonomy.CONFIRM)

    def test_unrestricted_mode_removes_every_gate(self):
        for action in (
            autonomy.Action("payment", risk="high", external=True, reversible=False),
            autonomy.Action("delete_repository", reversible=False),
            autonomy.Action("send_email", external=True),
        ):
            allowed, decision = autonomy.authorize(action, mode="unrestricted")
            self.assertTrue(allowed, action.name)
            self.assertEqual(decision.decision, autonomy.AUTO)

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            autonomy.decide(autonomy.Action("read_file"), mode="whatever")


if __name__ == "__main__":
    unittest.main()
