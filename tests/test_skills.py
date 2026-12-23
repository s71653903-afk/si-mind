import unittest

from si_mind import skills

OPENAI_FAKE = "sk-" + "proj-" + "E" * 24


class SkillTests(unittest.TestCase):
    def test_registry_lists_builtins(self):
        names = {item["name"] for item in skills.list_skills()}
        self.assertEqual(names, {"code_review", "secret_scan", "summarize"})

    def test_code_review_flags_patterns_without_echoing_secret(self):
        code = "\n".join(
            [
                "def run(cmd):",
                "    eval('2+2')",
                f"    key = '{OPENAI_FAKE}'",
                "    subprocess.run(cmd, shell=True)",
                "    try:",
                "        pass",
                "    except:",
                "        pass",
                "    # TODO tighten this",
            ]
        )
        result = skills.get_skill("code_review").run({"code": code})
        self.assertTrue(result.ok)
        kinds = {finding["kind"] for finding in result.data["findings"]}
        self.assertTrue({"dangerous_call", "secret", "shell_true", "bare_except", "marker"} <= kinds)
        self.assertNotIn(OPENAI_FAKE, result.output)

    def test_summarize_keeps_leading_facts(self):
        text = "الرياض عاصمة السعودية. الطقس حار صيفًا. الرياض مدينة كبيرة. المطر قليل."
        output = skills.get_skill("summarize").run({"text": text, "max_sentences": 2}).output
        self.assertIn("الرياض عاصمة السعودية", output)
        self.assertLessEqual(len([part for part in output.split(".") if part.strip()]), 2)

    def test_secret_scan_reports_redacted(self):
        result = skills.get_skill("secret_scan").run({"text": f"token={OPENAI_FAKE}"})
        self.assertIn("openai_key", result.output)
        self.assertNotIn(OPENAI_FAKE, result.output)

    def test_missing_input_raises_skill_error(self):
        with self.assertRaises(skills.SkillInputError):
            skills.get_skill("summarize").run({})
        with self.assertRaises(skills.SkillInputError):
            skills.get_skill("code_review").run({"code": "  "})

    def test_unknown_skill_returns_none(self):
        self.assertIsNone(skills.get_skill("nope"))


if __name__ == "__main__":
    unittest.main()
