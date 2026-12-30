import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import quality


def good_pack():
    scenes = [{
        "narration": ("At dawn the relief boat found the lighthouse empty, "
                      "the table set for dinner, and one chair lying on "
                      "its side by the door. " * 3),
        "keyword": "lighthouse storm, ocean waves, old door",
        "heading": "The Empty Lighthouse",
        "photo": "Flannan Isles lighthouse",
    }] * 18
    return {
        "topic": "The Flannan Isles Lighthouse Mystery",
        "title": "Unsolved Mysteries Documentary: The Lighthouse Keepers Who Vanished",
        "thumb_text": "VANISHED AT DAWN",
        "tags": ["flannan isles"] * 10,
        "hashtags": ["mystery", "Mystery", "#unsolved"],
        "scenes": scenes,
    }


class TitleTests(unittest.TestCase):
    def test_generic_prefix_stripped(self):
        self.assertEqual(
            quality.clean_title(
                "Unsolved Mysteries Documentary: The Flannan Isle Vanishing"),
            "The Flannan Isle Vanishing")
        self.assertEqual(
            quality.clean_title("unsolved mysteries documentary: The Isdal Woman"),
            "The Isdal Woman")

    def test_shorts_title_single_hashtag(self):
        title = quality.shorts_title("The Man With No Name #shorts #Shorts")
        self.assertEqual(title.count("#Shorts"), 1)
        self.assertTrue(title.endswith("#Shorts"))

    def test_hashtags_deduped(self):
        self.assertEqual(
            quality.clean_hashtags(["mystery", "Mystery", "#unsolved"]),
            ["#mystery", "#unsolved"])


class GateTests(unittest.TestCase):
    def test_good_pack_scores_high_and_goes_public(self):
        score, issues = quality.score_package(good_pack(), [])
        self.assertGreaterEqual(score, 60, issues)
        self.assertEqual(quality.gate_decision(score, issues), "public")

    def test_duplicate_never_public(self):
        pack = good_pack()
        score, issues = quality.score_package(
            pack, ["The Ghost Lighthouse of Eilean Mor"])
        self.assertTrue(any(i.startswith("duplicate") for i in issues))
        self.assertEqual(quality.gate_decision(score, issues, "private"),
                         "private")
        self.assertEqual(quality.gate_decision(score, issues, "skip"),
                         "skip")

    def test_weak_pack_privated(self):
        pack = {"topic": "Something", "title": "Mystery",
                "thumb_text": "one two three four five six",
                "tags": [], "scenes": [{"narration": "Short."}]}
        score, issues = quality.score_package(pack, [])
        self.assertLess(score, 60)
        self.assertEqual(quality.gate_decision(score, issues), "private")


class ThumbnailScoreTests(unittest.TestCase):
    def test_better_metrics_win(self):
        weak = {"path": "a", "metrics": {"contrast": 10, "brightness": 240,
                                         "text_coverage": 0.5,
                                         "text_height_ratio": 0.05}}
        strong = {"path": "b", "metrics": {"contrast": 70, "brightness": 105,
                                           "text_coverage": 0.15,
                                           "text_height_ratio": 0.2}}
        self.assertEqual(
            quality.choose_thumbnail_variant([weak, strong])["path"], "b")
        self.assertGreater(quality.score_thumbnail_metrics(strong["metrics"]),
                           quality.score_thumbnail_metrics(weak["metrics"]))


if __name__ == "__main__":
    unittest.main()
