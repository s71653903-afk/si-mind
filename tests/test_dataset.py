import json
import tempfile
import unittest
from pathlib import Path

from si_mind import store
from si_mind.training import dataset


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = Path(self.folder.name) / "train.db"
        store.init_db(self.db)
        conversation = store.create_conversation(self.db, "اختبار")
        message_id = store.save_exchange(
            self.db, conversation, "كم المبيعات؟", "المبيعات 10000.", "openai"
        )
        self.conversation = conversation
        self.message_id = message_id

    def tearDown(self):
        self.folder.cleanup()

    def test_build_writes_splits_and_stats(self):
        out = Path(self.folder.name) / "set"
        stats = dataset.build(self.db, out, val_percent=0)
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["train"], 1)
        self.assertEqual(stats["val"], 0)
        record = json.loads((out / "train.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(record["messages"][0]["content"], "كم المبيعات؟")
        saved = json.loads((out / "stats.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["total"], 1)

    def test_rating_filter_excludes_unrated_pairs(self):
        out = Path(self.folder.name) / "rated"
        stats = dataset.build(self.db, out, min_rating=4, val_percent=0)
        self.assertEqual(stats["total"], 0)

    def test_rating_filter_keeps_high_rated_pairs(self):
        store.add_feedback(self.db, self.conversation, 5, self.message_id)
        out = Path(self.folder.name) / "rated-ok"
        stats = dataset.build(self.db, out, min_rating=4, val_percent=100)
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["val"], 1)

    def test_identical_records_are_written_once(self):
        store.save_exchange(self.db, self.conversation, "كم المبيعات؟", "المبيعات 10000.", "openai")
        out = Path(self.folder.name) / "dedupe"
        stats = dataset.build(self.db, out, val_percent=0)
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["duplicates_removed"], 1)

    def test_same_prompt_never_crosses_splits(self):
        second = store.create_conversation(self.db, "ثانية")
        store.save_exchange(self.db, second, "كم المبيعات؟", "المبيعات 10000 في ديسمبر.", "openai")
        out = Path(self.folder.name) / "grouped"
        stats = dataset.build(self.db, out, val_percent=50)
        self.assertEqual(stats["groups"], 1)
        self.assertIn(stats["train"], (0, 2))
        self.assertIn(stats["val"], (0, 2))

    def test_no_temporary_file_is_left_behind(self):
        out = Path(self.folder.name) / "clean"
        dataset.build(self.db, out, val_percent=0)
        self.assertFalse((out / ".all.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
