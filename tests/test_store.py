import json
import tempfile
import unittest
from pathlib import Path

from si_mind import store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = Path(self.folder.name) / "test.db"
        store.init_db(self.db)

    def tearDown(self):
        self.folder.cleanup()

    def test_exchange_persists_and_titles_conversation(self):
        conversation = store.create_conversation(self.db)
        message_id = store.save_exchange(self.db, conversation, "سؤال تجريبي", "إجابة", "openai")
        self.assertIsInstance(message_id, int)
        self.assertTrue(store.conversation_exists(self.db, conversation))
        self.assertEqual(store.list_conversations(self.db)[0]["title"], "سؤال تجريبي")
        messages = store.get_messages(self.db, conversation)
        self.assertEqual([item["role"] for item in messages], ["user", "assistant"])

    def test_history_respects_char_budget(self):
        conversation = store.create_conversation(self.db)
        store.save_exchange(self.db, conversation, "ا" * 100, "ب" * 100, "openai")
        history = store.load_history(self.db, conversation, char_budget=120)
        self.assertEqual(sum(len(item["content"]) for item in history), 120)

    def test_conversation_delete_cascades(self):
        conversation = store.create_conversation(self.db)
        store.save_exchange(self.db, conversation, "س", "ج", "openai")
        self.assertTrue(store.delete_conversation(self.db, conversation))
        self.assertEqual(store.get_messages(self.db, conversation), [])

    def test_knowledge_search_finds_arabic_document(self):
        store.add_knowledge(self.db, "سياسة الإرجاع", "يمكن إعادة المنتجات خلال ثلاثين يومًا.")
        store.add_knowledge(self.db, "دليل الدعم", "تواصل مع فريق الدعم عبر البريد.")
        titles = [item["title"] for item in store.search_knowledge(self.db, "ما سياسة الإرجاع؟")]
        self.assertIn("سياسة الإرجاع", titles)
        self.assertNotIn("دليل الدعم", titles)

    def test_knowledge_limit_is_atomic(self):
        self.assertIsNotNone(store.add_knowledge(self.db, "أ", "نص أول", max_documents=1))
        self.assertIsNone(store.add_knowledge(self.db, "ب", "نص ثانٍ", max_documents=1))
        self.assertEqual(len(store.list_knowledge(self.db)), 1)

    def test_knowledge_rejects_oversized_or_empty(self):
        self.assertIsNone(store.add_knowledge(self.db, "عنوان", "ن" * 50, max_chars=10))
        self.assertIsNone(store.add_knowledge(self.db, "  ", "نص"))

    def test_feedback_and_dataset_export(self):
        conversation = store.create_conversation(self.db)
        message_id = store.save_exchange(self.db, conversation, "سؤال", "جواب", "openai")
        self.assertIsNotNone(store.add_feedback(self.db, conversation, 5, message_id, "مفيد"))
        self.assertIsNone(store.add_feedback(self.db, conversation, 9))
        self.assertIsNone(store.add_feedback(self.db, "0" * 36, 4))

        destination = Path(self.folder.name) / "dataset.jsonl"
        self.assertEqual(store.export_training_jsonl(self.db, destination, min_rating=4), 1)
        record = json.loads(destination.read_text(encoding="utf-8").strip())
        self.assertEqual(record["rating"], 5)
        self.assertEqual(record["messages"][-1]["content"], "جواب")
        self.assertEqual(store.export_training_jsonl(self.db, destination, min_rating=5), 1)
        self.assertEqual(store.dataset_stats(self.db)["feedback"], 1)


if __name__ == "__main__":
    unittest.main()
