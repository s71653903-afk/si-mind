import unittest

from si_mind.config import Settings, load_env_file


class SettingsTests(unittest.TestCase):
    def test_defaults_are_loopback(self):
        settings = Settings()
        self.assertTrue(settings.host_is_loopback())
        self.assertEqual(settings.validation_errors(), [])

    def test_env_overrides_and_parsing(self):
        settings = Settings.from_env(
            {"PORT": "9090", "HOST": "0.0.0.0", "SI_ALLOWED_HOSTS": "a.test, b.test", "SI_RATE_LIMIT_PER_MINUTE": "7"}
        )
        self.assertEqual(settings.port, 9090)
        self.assertEqual(settings.allowed_hosts, ("a.test", "b.test"))
        self.assertEqual(settings.rate_limit_per_minute, 7)

    def test_non_loopback_requires_token(self):
        settings = Settings.from_env({"HOST": "0.0.0.0"})
        self.assertIn("SI_API_TOKEN", " ".join(settings.validation_errors()))
        with self.assertRaises(ValueError):
            settings.require_valid()

    def test_short_token_is_rejected(self):
        settings = Settings.from_env({"HOST": "0.0.0.0", "SI_API_TOKEN": "short"})
        self.assertTrue(any("at least 16" in item for item in settings.validation_errors()))

    def test_bad_integer_raises(self):
        with self.assertRaises(ValueError):
            Settings.from_env({"PORT": "not-a-number"})

    def test_env_file_parser_ignores_comments_and_quotes(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text("# comment\nA=1\nB='two'\ninvalid line\n", encoding="utf-8")
            values = load_env_file(path)
        self.assertEqual(values, {"A": "1", "B": "two"})


if __name__ == "__main__":
    unittest.main()
