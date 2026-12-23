import unittest

from si_mind.router import route_provider


class RouterTests(unittest.TestCase):
    def test_whole_word_matching_avoids_false_positives(self):
        self.assertEqual(route_provider("What is the capital of France?", "claude"), "claude")
        self.assertEqual(route_provider("explain classic literature", "claude"), "claude")

    def test_code_terms_route_to_openai(self):
        self.assertEqual(route_provider("Fix this Python API bug", "claude"), "openai")
        self.assertEqual(route_provider("ساعدني في كود بايثون", "claude"), "openai")

    def test_analysis_terms_route_to_claude(self):
        self.assertEqual(route_provider("Analyze the architecture and plan", "openai"), "claude")
        self.assertEqual(route_provider("حلل المعمارية", "openai"), "claude")

    def test_default_is_used_when_nothing_matches(self):
        self.assertEqual(route_provider("السلام عليكم", "github"), "github")


if __name__ == "__main__":
    unittest.main()
