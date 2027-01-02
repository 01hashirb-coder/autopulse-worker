import unittest
import comments

class TestShouldReply(unittest.TestCase):
    def test_normal(self):
        self.assertTrue(comments.should_reply("Great video!", "UCx", "UCme", False))
    def test_own(self):
        self.assertFalse(comments.should_reply("hi", "UCme", "UCme", False))
    def test_already(self):
        self.assertFalse(comments.should_reply("hi", "UCx", "UCme", True))
    def test_spam(self):
        self.assertFalse(comments.should_reply("earn $ crypto whatsapp", "UCx", "UCme", False))
    def test_empty(self):
        self.assertFalse(comments.should_reply("  ", "UCx", "UCme", False))

if __name__ == "__main__":
    unittest.main()

import seo
class TestSeoIntent(unittest.TestCase):
    def test_block(self):
        d = seo.build_description({"topic": "the Gardner heist",
                                   "description": "A story.",
                                   "tags": ["gardner heist"]})
        self.assertIn("what really happened in the Gardner heist", d)
