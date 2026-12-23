import unittest

from si_mind import grounding


class CheckTests(unittest.TestCase):
    def test_number_present_in_evidence_is_supported(self):
        report = grounding.check("ارتفعت إلى 10000 في ديسمبر", ["ارتفعت إلى 10000 في ديسمبر"])
        self.assertTrue(report.grounded)
        self.assertEqual(report.unsupported, ())

    def test_number_absent_is_flagged(self):
        report = grounding.check("ارتفعت إلى 99999", ["ارتفعت إلى 10000"])
        self.assertFalse(report.grounded)
        self.assertIn("99999", report.unsupported)

    def test_separators_do_not_hide_a_match(self):
        report = grounding.check("المبلغ 10,000 ريال", ["المبلغ 10000 ريال"])
        self.assertTrue(report.grounded)

    def test_empty_answer_is_grounded(self):
        report = grounding.check("", ["أي نص"])
        self.assertTrue(report.grounded)
        self.assertEqual(report.checked, ())

    def test_note_mentions_first_unsupported_values(self):
        report = grounding.check("1 22 333", ["لا شيء"])
        note = report.note()
        self.assertIn("1", note)
        self.assertIn("22", note)

    def test_arabic_indic_digits_match_ascii(self):
        report = grounding.check("المبلغ ١٠٠٠٠ ريال", ["المبلغ 10000 ريال"])
        self.assertTrue(report.grounded)

    def test_persian_digits_match_ascii(self):
        report = grounding.check("المبلغ ۱۰۰۰۰", ["المبلغ 10000"])
        self.assertTrue(report.grounded)

    def test_as_dict_shape(self):
        payload = grounding.check("42", ["42"]).as_dict()
        self.assertEqual(payload["grounded"], True)
        self.assertEqual(payload["checked"], ["42"])


if __name__ == "__main__":
    unittest.main()
