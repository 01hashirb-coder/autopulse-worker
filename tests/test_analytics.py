import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import analytics


class AnalyticsPureTests(unittest.TestCase):
    def test_parse_report(self):
        headers = [{"name": "video"}, {"name": "views"},
                   {"name": "averageViewPercentage"}]
        rows = [["abc", 120, 45.5], ["xyz", 3, 10]]
        parsed = analytics.parse_report(headers, rows)
        self.assertEqual(parsed["abc"]["views"], 120.0)
        self.assertEqual(parsed["xyz"]["averageViewPercentage"], 10.0)

    def test_signal_score_rewards_retention(self):
        low = {"views": 1000, "averageViewPercentage": 15,
               "estimatedMinutesWatched": 200, "subscribersGained": 0}
        high = {"views": 1000, "averageViewPercentage": 55,
                "estimatedMinutesWatched": 900, "subscribersGained": 4}
        self.assertGreater(analytics.signal_score(high),
                           analytics.signal_score(low))
        self.assertEqual(analytics.signal_score({}), 0.0)

    def test_fetch_without_ids_is_empty_and_offline(self):
        self.assertEqual(analytics.fetch_video_signals([]), {})


if __name__ == "__main__":
    unittest.main()
