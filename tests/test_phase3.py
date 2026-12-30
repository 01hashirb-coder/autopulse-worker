import datetime as dt
import json
import os
import tempfile
import unittest

import manager
import trends

NOW = dt.datetime(2026, 12, 31, tzinfo=dt.timezone.utc)


def video(vid, title, views, days_ago, tags=(), channel="c1", desc=""):
    return {"id": vid, "title": title, "description": desc,
            "tags": list(tags), "views": views, "likes": views // 20,
            "published_at": (NOW - dt.timedelta(days=days_ago)).isoformat(),
            "channel_id": channel, "channel_title": channel}


FIXTURE = [
    video("a", "The Somerton Man: Nobody Knows His Name?", 90000, 3,
          ["unsolved mysteries", "somerton man", "true crime"]),
    video("b", "3 Lighthouse Keepers Vanished in 1900", 60000, 4,
          ["unsolved mysteries", "lighthouse mystery", "true crime"]),
    video("c", "Unsolved Mysteries Documentary: The Dark Secret", 3000, 5,
          ["unsolved mysteries", "documentary"]),
    video("d", "What Happened to the Missing Hiker?", 4000, 6,
          ["missing person", "true crime"]),
    video("e", "The Lead Masks Nobody Can Explain", 200000, 2,
          ["unsolved mysteries", "lead masks", "brazil mystery"]),
    video("f", "A Strange Case in the Valley", 2000, 7,
          ["true crime"], channel="c2"),
]


class TrendAnalysisTests(unittest.TestCase):
    def test_extract_tags_ranked_and_deduped(self):
        tags = trends.extract_tags(FIXTURE, now=NOW)
        names = [t["tag"] for t in tags]
        self.assertEqual(names[0], "unsolved mysteries")
        self.assertIn("true crime", names)
        self.assertEqual(len(names), len(set(names)))

    def test_title_patterns(self):
        p = trends.title_patterns(FIXTURE)
        self.assertEqual(p["sample"], 6)
        self.assertGreater(p["question_pct"], 0)
        self.assertGreater(p["number_pct"], 0)
        self.assertGreater(p["colon_pct"], 0)
        self.assertIn("vanished", p["power_words"])
        self.assertGreater(p["median_title_chars"], 10)

    def test_outlier_scoring(self):
        rows = trends.outlier_scores(FIXTURE, now=NOW)
        self.assertEqual(rows[0]["id"], "e")  # 100k/day vs low median
        self.assertTrue(rows[0]["is_outlier"])
        self.assertFalse(rows[-1]["is_outlier"])

    def test_hook_phrases_and_saturated(self):
        hooks = trends.hook_phrases(FIXTURE)
        self.assertIn("unsolved mysteries documentary", hooks["saturated"])

    def test_analyse_and_brief(self):
        brief = trends.analyse(FIXTURE, niche="unsolved mysteries", now=NOW)
        self.assertEqual(brief["sample_size"], 6)
        text = trends.format_brief(brief)
        self.assertIn("TREND BRIEF", text)
        self.assertIn("never copy", text)
        self.assertIn("irrelevant trending tags hurt", text)
        self.assertEqual(trends.format_brief({}), "")
        snap = trends.snapshot(brief, ["somerton man"],
                               "The Somerton Man: 1948?")
        self.assertEqual(snap["used_tags"], ["somerton man"])
        self.assertTrue(snap["title_has_question"])
        self.assertTrue(snap["title_has_number"])


class TagRecommenderTests(unittest.TestCase):
    def test_relevant_trend_tags_only(self):
        trend_tags = [{"tag": "unsolved mysteries", "score": 9},
                      {"tag": "football highlights", "score": 99},
                      {"tag": "somerton man mystery", "score": 5}]
        out = trends.recommend_tags(
            ["Somerton Man", "somerton man"], trend_tags,
            topic="The Somerton Man Mystery",
            title="The Somerton Man: Nobody Knows His Name",
            niche="unsolved mysteries documentary")
        self.assertIn("unsolved mysteries", out)
        self.assertIn("somerton man mystery", out)
        self.assertNotIn("football highlights", out)
        self.assertEqual(out.count("somerton man"), 1)  # deduped

    def test_limits_enforced(self):
        many = [f"tag number {i} with extra words" for i in range(40)]
        out = trends.recommend_tags(many, [], topic="x", max_tags=15,
                                    max_chars=120)
        self.assertLessEqual(len(out), 15)
        self.assertLessEqual(sum(len(t) + 3 for t in out), 120)
        long_tag = trends.recommend_tags(["x" * 200], [], topic="x")
        self.assertLessEqual(len(long_tag[0]), 100)

    def test_relevance_scoring(self):
        self.assertEqual(trends.tag_relevance(
            "football", topic="Somerton Man", niche="unsolved mysteries"), 0.0)
        self.assertGreater(trends.tag_relevance(
            "unsolved mysteries", niche="unsolved mysteries documentary"), 0.9)


class CacheTests(unittest.TestCase):
    def test_ttl_and_reuse(self):
        with tempfile.TemporaryDirectory() as base:
            path = os.path.join(base, "trend_cache.json")
            calls = []
            fetch = lambda niche: calls.append(niche) or FIXTURE
            brief = trends.get_trend_brief("Unsolved Mysteries", fetch,
                                           cache_path=path, ttl_hours=12,
                                           now=NOW)
            self.assertEqual(brief["sample_size"], 6)
            again = trends.get_trend_brief(
                "unsolved mysteries", fetch, cache_path=path,
                ttl_hours=12, now=NOW + dt.timedelta(hours=5))
            self.assertEqual(len(calls), 1)  # cache reused, quota saved
            self.assertEqual(again["sample_size"], 6)
            trends.get_trend_brief("unsolved mysteries", fetch,
                                   cache_path=path, ttl_hours=12,
                                   now=NOW + dt.timedelta(hours=13))
            self.assertEqual(len(calls), 2)  # expired -> refetch

    def test_fetch_failure_falls_back(self):
        with tempfile.TemporaryDirectory() as base:
            path = os.path.join(base, "trend_cache.json")
            def boom(niche):
                raise RuntimeError("quota")
            self.assertEqual(trends.get_trend_brief(
                "niche", boom, cache_path=path, now=NOW), {})
            # stale cache beats nothing
            trends.get_trend_brief("niche", lambda n: FIXTURE,
                                   cache_path=path, now=NOW)
            stale = trends.get_trend_brief(
                "niche", boom, cache_path=path, ttl_hours=1,
                now=NOW + dt.timedelta(days=2))
            self.assertEqual(stale["sample_size"], 6)

    def test_ttl_env(self):
        self.assertEqual(trends.ttl_from_env({}), 12.0)
        self.assertEqual(trends.ttl_from_env({"TREND_CACHE_HOURS": "6"}), 6.0)
        self.assertEqual(trends.ttl_from_env({"TREND_CACHE_HOURS": "x"}), 12.0)


class ManagerTests(unittest.TestCase):
    def test_health_checks_names_only(self):
        with tempfile.TemporaryDirectory() as base:
            with open(os.path.join(base, "registry.json"), "w") as f:
                f.write("{broken")
            checks = manager.health_checks({}, base=base)
            by_name = {c["check"]: c for c in checks}
            self.assertEqual(by_name["secrets"]["level"], "error")
            self.assertIn("YOUTUBE_API_KEY", by_name["secrets"]["detail"])
            self.assertEqual(by_name["state:registry.json"]["level"], "error")
            env = {name: "x" for name in manager.REQUIRED_SECRETS}
            ok = {c["check"]: c for c in manager.health_checks(env, base=base)}
            self.assertEqual(ok["secrets"]["level"], "ok")

    def test_daily_report(self):
        videos = [{"id": "a", "snippet": {
                        "title": "The Somerton Man",
                        "publishedAt": NOW.isoformat()},
                    "statistics": {"viewCount": "1200", "likeCount": "30"}},
                   {"id": "b", "snippet": {
                        "title": "Old Case",
                        "publishedAt": (NOW - dt.timedelta(days=20)).isoformat()},
                    "statistics": {"viewCount": "300", "likeCount": "5"}}]
        brief = trends.analyse(FIXTURE, niche="unsolved mysteries", now=NOW)
        text = manager.daily_report(
            videos=videos,
            signals={"a": {"averageViewPercentage": 42.0,
                           "estimatedMinutesWatched": 900}},
            experiment_log={"b": [{"date": NOW.isoformat(),
                                   "changes": ["naya thumbnail: X"]}]},
            trend_brief=brief,
            health=[{"level": "ok", "check": "secrets", "detail": "present"}],
            errors=["quotaExceeded on search.list"], now=NOW)
        self.assertIn("# Channel report", text)
        self.assertIn("1 published today", text)
        self.assertIn("Average retention: 42.0%", text)
        self.assertIn("Experiments running", text)
        self.assertIn("naya thumbnail", text)
        self.assertIn("quotaExceeded", text)
        self.assertIn("Next angles", text)


if __name__ == "__main__":
    unittest.main()
