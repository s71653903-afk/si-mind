import unittest

from si_mind import consensus


ENV = {"OPENAI_API_KEY": "a", "ANTHROPIC_API_KEY": "b"}
DOCS = [{"title": "تقرير", "content": "المبيعات 10000 ريال"}]


class ChainTests(unittest.TestCase):
    def test_preferred_provider_comes_first(self):
        chain = consensus.provider_chain("claude", ENV)
        self.assertEqual(chain[0], "claude")
        self.assertIn("openai", chain)

    def test_unconfigured_provider_is_not_added(self):
        chain = consensus.provider_chain("openai", {"OPENAI_API_KEY": "a"})
        self.assertEqual(chain, ["openai"])

    def test_unknown_preferred_falls_back_to_openai(self):
        self.assertEqual(consensus.provider_chain("nope", {})[0], "openai")


class RunTests(unittest.TestCase):
    def test_every_configured_provider_is_asked(self):
        calls = []

        def generate(provider, prompt):
            calls.append(provider)
            return "المبيعات 10000"

        result = consensus.run("كم المبيعات؟", DOCS, "openai", generate, ENV)
        self.assertEqual(calls, ["openai", "claude"])
        self.assertEqual(result["providers"], ["openai", "claude"])
        self.assertEqual(result["provider"], "openai")

    def test_disagreement_is_reported(self):
        answers = {"openai": "المبيعات 10000", "claude": "المبيعات 12000"}

        def generate(provider, prompt):
            return answers[provider]

        result = consensus.run("كم المبيعات؟", DOCS, "openai", generate, ENV)
        self.assertIn("12000", result["disputed"])
        self.assertFalse(result["grounded"])

    def test_agreement_keeps_answer_grounded(self):
        def generate(provider, prompt):
            return "المبيعات 10000"

        result = consensus.run("كم المبيعات؟", DOCS, "openai", generate, ENV)
        self.assertEqual(result["disputed"], [])
        self.assertTrue(result["grounded"])

    def test_refusal_from_one_provider_is_skipped(self):
        def generate(provider, prompt):
            if provider == "openai":
                return "لا أستطيع المساعدة"
            return "المبيعات 10000"

        result = consensus.run("كم المبيعات؟", DOCS, "openai", generate, ENV)
        self.assertFalse(result["refused"])
        self.assertIn("المبيعات", result["answer"])


if __name__ == "__main__":
    unittest.main()
