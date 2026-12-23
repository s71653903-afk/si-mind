import unittest

from si_mind import agent


DOC = {"title": "تقرير المبيعات", "content": "بلغت المبيعات 10000 ريال في ديسمبر."}


class PlanTests(unittest.TestCase):
    def test_plan_selects_skills_from_message(self):
        result = agent.plan("لخص هذا الكود وأصلح الخطأ")
        names = [item["name"] for item in result["skills"]]
        self.assertIn("summarize", names)
        self.assertIn("code_review", names)

    def test_plan_lists_documents_without_content(self):
        result = agent.plan("ما المبيعات؟", [DOC])
        self.assertEqual(result["documents"], [{"title": "تقرير المبيعات"}])
        self.assertNotIn("10000", str(result["documents"]))

    def test_plan_ignores_broken_documents(self):
        result = agent.plan("سؤال", [{"title": "بلا نص"}, "not a dict"])
        self.assertEqual(result["documents"], [])

    def test_prompt_without_evidence_forbids_inventing_numbers(self):
        prompt = agent.build_prompt("كم المبيعات؟", [])
        self.assertIn("لا تخترع", prompt)


class RunTests(unittest.TestCase):
    def test_supported_answer_stays_unchanged(self):
        result = agent.run(
            "كم المبيعات؟",
            lambda prompt: "المبيعات 10000 ريال حسب تقرير المبيعات.",
            [DOC],
        )
        self.assertTrue(result["grounded"])
        self.assertEqual(result["answer"], "المبيعات 10000 ريال حسب تقرير المبيعات.")

    def test_fabricated_number_is_flagged_in_answer(self):
        result = agent.run("كم المبيعات؟", lambda prompt: "المبيعات 77777 ريال.", [DOC])
        self.assertFalse(result["grounded"])
        self.assertIn("تنبيه استناد", result["answer"])
        self.assertIn("77777", result["answer"])

    def test_non_strict_mode_keeps_answer_clean(self):
        result = agent.run(
            "كم المبيعات؟", lambda prompt: "المبيعات 77777 ريال.", [DOC], strict=False
        )
        self.assertFalse(result["grounded"])
        self.assertNotIn("تنبيه استناد", result["answer"])

    def test_prompt_sent_to_model_carries_evidence(self):
        seen = {}

        def generator(prompt: str) -> str:
            seen["prompt"] = prompt
            return "10000"

        agent.run("كم المبيعات؟", generator, [DOC])
        self.assertIn("تقرير المبيعات", seen["prompt"])
        self.assertIn("10000", seen["prompt"])

    def test_skill_output_becomes_evidence(self):
        result = agent.run("لخص النص التالي", lambda prompt: "لا أرقام", [])
        self.assertIn("skills", result)


if __name__ == "__main__":
    unittest.main()
