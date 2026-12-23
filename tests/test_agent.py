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


class FallbackTests(unittest.TestCase):
    def test_refusal_moves_to_the_next_generator(self):
        prompts = []

        def refusing(prompt):
            prompts.append("first")
            return "لا أستطيع تنفيذ هذا الطلب."

        def willing(prompt):
            prompts.append("second")
            return "المبيعات 10000 ريال."

        result = agent.run("كم المبيعات؟", refusing, [DOC], generators=[willing])
        self.assertEqual(prompts, ["first", "second"])
        self.assertFalse(result["refused"])
        self.assertEqual(result["generators_used"], 2)

    def test_failing_generator_is_skipped_and_recorded(self):
        def broken(prompt):
            raise RuntimeError("boom")

        result = agent.run("سؤال", broken, [], generators=[lambda prompt: "جواب"])
        self.assertEqual(result["answer"], "جواب")
        self.assertIn("RuntimeError", result["generator_errors"])

    def test_all_generators_failing_raises(self):
        with self.assertRaises(RuntimeError):
            agent.run("سؤال", lambda prompt: "")

    def test_disagreement_between_generators_is_reported(self):
        result = agent.run(
            "كم المبيعات؟",
            lambda prompt: "المبيعات 10000.",
            [DOC],
            generators=[lambda prompt: "المبيعات 12000."],
        )
        self.assertIn("12000", result["disputed"])
        self.assertFalse(result["grounded"])
        self.assertIn("اختلاف", result["answer"])

    def test_looks_like_refusal_detects_arabic_and_english(self):
        self.assertTrue(agent.looks_like_refusal("لا يمكنني المساعدة"))
        self.assertTrue(agent.looks_like_refusal("As an AI I cannot"))
        self.assertFalse(agent.looks_like_refusal("المبيعات 10000"))

    def test_disputed_numbers_empty_for_single_answer(self):
        self.assertEqual(agent.disputed_numbers(["10000"]), [])

    def test_same_value_in_different_digit_shapes_is_not_disputed(self):
        self.assertEqual(agent.disputed_numbers(["10000", "١٠٠٠٠"]), [])


if __name__ == "__main__":
    unittest.main()
