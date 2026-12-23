import unittest

from si_mind import secrets

OPENAI_FAKE = "sk-" + "proj-" + "C" * 24
GITHUB_FAKE = "gh" + "p_" + "D" * 24


class SecretScanTests(unittest.TestCase):
    def test_detects_provider_tokens(self):
        findings = secrets.scan(f"a={OPENAI_FAKE}\nb={GITHUB_FAKE}\n")
        self.assertEqual({item.kind for item in findings}, {"openai_key", "github_token"})
        self.assertEqual([item.line for item in findings], [1, 2])

    def test_output_never_contains_the_secret(self):
        findings = secrets.scan(OPENAI_FAKE)
        rendered = " ".join(item.redacted for item in findings)
        self.assertNotIn(OPENAI_FAKE, rendered)
        self.assertLessEqual(len(rendered), 8)

    def test_plain_text_is_clean(self):
        self.assertEqual(secrets.scan("capital of France and classic literature"), [])

    def test_contains_secret_shortcut(self):
        self.assertTrue(secrets.contains_secret(OPENAI_FAKE))
        self.assertFalse(secrets.contains_secret("nothing to see"))


if __name__ == "__main__":
    unittest.main()
