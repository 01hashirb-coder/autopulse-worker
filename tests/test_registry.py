import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import registry


class DedupTests(unittest.TestCase):
    def test_exact_and_near_duplicate(self):
        existing = ["The Isdal Woman Mystery"]
        self.assertTrue(registry.is_duplicate("Isdal Woman case", existing))
        self.assertTrue(registry.is_duplicate(
            "The chilling Isdal Woman case", existing))

    def test_alias_duplicate(self):
        existing = ["The Flannan Isles Lighthouse Mystery"]
        self.assertTrue(registry.is_duplicate(
            "The Ghost Lighthouse of Eilean Mor", existing))

    def test_different_topics_pass(self):
        existing = ["The Isdal Woman Mystery", "The Somerton Man Mystery"]
        self.assertFalse(registry.is_duplicate(
            "The Hinterkaifeck Murders", existing))
        self.assertFalse(registry.is_duplicate(
            "The Disappearance of Lars Mittank", existing))


class MigrationTests(unittest.TestCase):
    def test_legacy_files_merged_without_loss(self):
        with tempfile.TemporaryDirectory() as base:
            with open(os.path.join(base, "used_topics.json"), "w") as f:
                json.dump(["The Isdal Woman Mystery"], f)
            with open(os.path.join(base, "shorts.json"), "w") as f:
                json.dump({"abc": {"topic": "The Lars Mittank case"}}, f)
            topics = registry.load_topics(base)
            self.assertEqual(len(topics), 2)
            registry.record_topic("The Hinterkaifeck Murders", "xyz",
                                  kind="long", base=base)
            topics = registry.load_topics(base)
            self.assertEqual(len(topics), 3)
            self.assertTrue(registry.is_duplicate(
                "Hinterkaifeck farm murders", topics))


if __name__ == "__main__":
    unittest.main()
