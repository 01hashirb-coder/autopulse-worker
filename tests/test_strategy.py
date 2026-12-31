import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import manager
import strategy


class TopicScoreTests(unittest.TestCase):
    def test_money_crime_beats_generic_horror(self):
        money = strategy.score_topic(
            "The $40 Million Bank Heist Nobody Solved",
            "The $40 Million Bank Heist That Vanished")
        generic = strategy.score_topic(
            "The Haunted Village Ghost Story", "A Scary Ghost Village")
        self.assertGreater(money["total"], generic["total"])
        self.assertIn("money", money["angle"])

    def test_advertiser_risk_penalised(self):
        clean = strategy.score_topic("The Missing Pilot of Flight 19")
        risky = strategy.score_topic(
            "The Brutal Gore Corpse Flight 19 Torture Case")
        self.assertLess(risky["components"]["advertiser"],
                        clean["components"]["advertiser"])

    def test_trend_underserved_bonus(self):
        brief = {"underserved": [{"keyword": "bank heist",
                                  "best_views_per_day": 5000, "videos": 2}]}
        scored = strategy.score_topic("The Unsolved Bank Heist of 1971",
                                      trend_brief=brief)
        self.assertEqual(scored["components"]["trend"], 9.0)

    def test_rank_topics_orders_by_score(self):
        ranked = strategy.rank_topics([
            "A Quiet Village Ghost Tale",
            "The Billion Dollar Crypto Fraud That Vanished"])
        self.assertIn("Crypto", ranked[0]["topic"])

    def test_weights_env_override(self):
        scored = strategy.score_topic(
            "The Bank Heist", env={"STRATEGY_WEIGHT_CPM": "10"})
        self.assertGreater(scored["total"], 0)


class PackagingTests(unittest.TestCase):
    def test_packaging_issues(self):
        pack = {"title": "Short", "thumb_text": "one two three four",
                "description": "tiny",
                "scenes": [{"narration": "Nothing about the title here "
                                        "at all in this opening line."}]}
        issues = strategy.packaging_issues(pack)
        self.assertTrue(any("3 words" in i for i in issues))
        self.assertTrue(any("description" in i for i in issues))

    def test_good_packaging_no_issues(self):
        pack = {"title": "The Lighthouse Keepers Who Vanished at Dawn",
                "thumb_text": "VANISHED AT DAWN",
                "description": " ".join(["word"] * 60),
                "scenes": [{"narration": "The lighthouse was empty at "
                                        "dawn and the keepers were gone "
                                        "without a trace that morning."}]}
        self.assertEqual(strategy.packaging_issues(pack), [])


class MonetisationTests(unittest.TestCase):
    def test_progress_and_pace(self):
        progress = strategy.monetisation_progress(
            subscribers=500, watch_hours=2000, subs_per_day=10,
            watch_hours_per_day=40, today=dt.date(2026, 12, 31))
        self.assertEqual(progress["subscribers"]["pct"], 50.0)
        self.assertEqual(progress["subscribers"]["days_at_current_pace"], 50)
        self.assertEqual(progress["watch_hours"]["days_at_current_pace"], 50)
        self.assertEqual(progress["projected_days"], 50)
        self.assertFalse(progress["eligible_now"])
        self.assertEqual(progress["days_to_2027_deadline"], 31)

    def test_eligible_via_shorts(self):
        progress = strategy.monetisation_progress(
            subscribers=1500, shorts_views_90d=12_000_000)
        self.assertTrue(progress["eligible_now"])

    def test_unknowns_not_faked(self):
        progress = strategy.monetisation_progress()
        self.assertIsNone(progress["subscribers"]["value"])
        self.assertIsNone(progress["projected_days"])
        text = "\n".join(strategy.format_monetisation(progress))
        self.assertIn("unknown", text)
        self.assertIn("2027-02-01", text)

    def test_report_includes_monetisation_and_budget(self):
        progress = strategy.monetisation_progress(
            subscribers=100, watch_hours=200, subs_per_day=5,
            watch_hours_per_day=10, today=dt.date(2026, 12, 31))
        report = manager.daily_report(
            videos=[], signals={}, monetisation=progress,
            budget=strategy.budget_plan(
                {"date": "2026-12-31", "gemini_calls": 1,
                 "youtube_units": 10, "pixabay_calls": 5}))
        self.assertIn("Monetisation pace", report)
        self.assertIn("Free-tier budget", report)


class BudgetTests(unittest.TestCase):
    def test_normal_tight_critical(self):
        caps = strategy.DEFAULT_CAPS
        normal = strategy.budget_plan(
            {"gemini_calls": 1, "youtube_units": 1, "pixabay_calls": 1})
        self.assertEqual(normal["mode"], "normal")
        self.assertEqual(normal["script_passes"], 3)
        tight = strategy.budget_plan(
            {"gemini_calls": int(caps["gemini_calls"] * 0.8),
             "youtube_units": 0, "pixabay_calls": 0})
        self.assertEqual(tight["mode"], "tight")
        self.assertEqual(tight["script_passes"], 2)
        critical = strategy.budget_plan(
            {"gemini_calls": caps["gemini_calls"] + 5,
             "youtube_units": 0, "pixabay_calls": 0})
        self.assertEqual(critical["mode"], "critical")
        self.assertEqual(critical["script_passes"], 1)
        self.assertEqual(critical["clips_per_long"], 1)

    def test_ledger_roundtrip_and_day_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "budget_ledger.json")
            day = dt.date(2026, 12, 31)
            strategy.record_usage("gemini_calls", 3, path=path, today=day)
            ledger = strategy.record_usage("pixabay_calls", 2, path=path,
                                           today=day)
            self.assertEqual(ledger["gemini_calls"], 3)
            self.assertEqual(ledger["pixabay_calls"], 2)
            fresh = strategy.load_ledger(path, today=dt.date(2027, 1, 1))
            self.assertEqual(fresh["gemini_calls"], 0)

    def test_caps_env_override(self):
        caps = strategy.budget_caps({"BUDGET_GEMINI_CALLS_DAY": "20"})
        self.assertEqual(caps["gemini_calls"], 20)


if __name__ == "__main__":
    unittest.main()
