import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mood
import seo
import shift
import viral


def pack():
    scenes = []
    narrations = [
        "At 7:12 pm the pilot radioed that a bright object was "
        "hovering above his plane, but why did the engine then fail?",
        "The log shows a second call minutes later, yet nobody on "
        "the ground saw anything in the clear evening sky that day.",
        "Search crews covered the strait for days and found no wreck, "
        "no oil, and no signal from the missing aircraft at all.",
        "But one witness report, filed years later, describes lights "
        "moving in a way no aircraft should move over the water.",
        "Investigators tested disorientation theory against the "
        "recordings and the weather records from that exact evening.",
        "The official report remains open, and the evidence still "
        "does not explain the final seventeen seconds of silence.",
    ]
    for i, text in enumerate(narrations * 3):
        scenes.append({"narration": text,
                       "keyword": f"airplane cockpit {i}, radar screen, ocean",
                       "heading": f"Beat {i}", "photo": "",
                       "start": i * 30})
    return {"topic": "Frederick Valentich disappearance",
            "title": "What Happened to the Pilot Over Bass Strait?",
            "thumb_text": "HE VANISHED", "hook": "HE VANISHED",
            "description": " ".join(["detail"] * 60),
            "tags": ["frederick valentich", "aviation mystery",
                     "bass strait", "cold case"],
            "hashtags": ["AviationMystery", "Unsolved"],
            "sources": ["Australian Department of Transport report"],
            "scenes": scenes}


class DescriptionTests(unittest.TestCase):
    def test_order_detail_timeline_credits_hashtags_comma_engaging(self):
        desc = seo.build_description(
            pack(), credits="Credits / licences:\n- Pixabay "
                           "(Pixabay Content License) x10")
        order = [desc.index("detail"), desc.index("Timeline / Chapters:"),
                 desc.index("Sources:"), desc.index("Credits / licences:"),
                 desc.index("#AviationMystery"),
                 desc.index("frederick valentich, aviation mystery"),
                 desc.index("Watch till the end")]
        self.assertEqual(order, sorted(order))

    def test_hashtags_capped_and_relevant(self):
        p = pack()
        p["hashtags"] = [f"tag{i}" for i in range(80)]
        p["tags"] = [f"topic {i}" for i in range(80)]
        desc = seo.build_description(p)
        hashtag_line = next(l for l in desc.splitlines()
                            if l.startswith("#"))
        self.assertLessEqual(len(hashtag_line.split()), seo.MAX_HASHTAGS)
        self.assertLess(len(desc), 5000)

    def test_clip_description_link_and_single_shorts_tag(self):
        desc = seo.clip_description({"part": 2, "total": 3}, pack(), "abc123")
        self.assertIn("https://youtu.be/abc123", desc)
        self.assertEqual(desc.count("#Shorts"), 1)


class RelevanceTests(unittest.TestCase):
    def test_relevant_clip_beats_generic(self):
        good = {"id": 1, "tags": "airplane cockpit, pilot, controls"}
        bad = {"id": 2, "tags": "dark, fog, forest, night"}
        self.assertGreater(viral.clip_relevance("airplane cockpit", good),
                           viral.clip_relevance("airplane cockpit", bad))
        accepted, rejected = viral.rank_clips("airplane cockpit",
                                              [bad, good])
        self.assertEqual([h["id"] for h in accepted], [1])
        self.assertEqual([h["id"] for h in rejected], [2])

    def test_generic_query_never_accepted_by_default(self):
        hit = {"id": 1, "tags": "dark mystery, fog"}
        accepted, _ = viral.rank_clips("dark mystery", [hit])
        self.assertEqual(accepted, [])

    def test_better_queries_no_generic_first(self):
        queries = viral.better_queries(
            "dark mystery", "The pilot saw lights over the ocean",
            "Final Transmission")
        self.assertNotIn("dark mystery", queries)
        self.assertIn("Final Transmission", queries)


class StoryTests(unittest.TestCase):
    def test_good_story_no_blockers(self):
        result = viral.viral_blockers(pack())
        self.assertEqual(result["blockers"], [], result)
        self.assertGreater(result["impression_proxy"]["score"], 50)

    def test_weak_hook_and_predictable_flagged(self):
        p = pack()
        p["scenes"][0]["narration"] = (
            "Welcome back, in this video we will talk about a pilot "
            "and his plane and many other things in a long slow way "
            "that goes on and on without any point at all today.")
        issues = viral.story_issues(p)
        self.assertTrue(any("hook" in i or "predictable" in i
                            for i in issues), issues)

    def test_generic_scene_keywords_flagged(self):
        p = pack()
        for scene in p["scenes"]:
            scene["keyword"] = "dark mystery"
        self.assertTrue(any("generic footage" in i
                            for i in viral.story_issues(p)))


class ShortsGateTests(unittest.TestCase):
    def test_vertical_short_ok(self):
        self.assertTrue(viral.validate_short(1080, 1920, 45)["ok"])

    def test_horizontal_rejected(self):
        result = viral.validate_short(1920, 1080, 45)
        self.assertFalse(result["ok"])
        self.assertIn("horizontal", result["issues"][0])

    def test_too_long_rejected_and_probe_parsing(self):
        self.assertFalse(viral.validate_short(1080, 1920, 240)["ok"])
        probe = {"streams": [{"codec_type": "video", "width": 1080,
                              "height": 1920}],
                 "format": {"duration": "42.5"}}
        self.assertTrue(viral.probe_short(probe)["ok"])


class MoodTests(unittest.TestCase):
    def test_mood_selection_and_override(self):
        self.assertEqual(mood.select_mood(topic="bank heist fraud"),
                         "investigative")
        self.assertEqual(mood.select_mood(topic="ship lighthouse ocean"),
                         "calm")
        self.assertEqual(mood.select_mood(env={"MUSIC_MOOD": "dark"}),
                         "dark")
        self.assertEqual(mood.select_mood(topic="unknown case"),
                         "suspense")

    def test_bed_command_distinct_per_mood(self):
        suspense = " ".join(mood.bed_command("suspense", 30))
        calm = " ".join(mood.bed_command("calm", 30))
        self.assertNotEqual(suspense, calm)
        self.assertIn("anoisesrc", suspense)
        self.assertIn("sine=frequency=", suspense)

    def test_voice_chain_and_mix(self):
        self.assertIn("acompressor", mood.voice_filter())
        self.assertIn("sidechaincompress", mood.mix_graph())
        self.assertIn("loudnorm", mood.voice_only_graph())
        self.assertEqual(mood.voice_filter({"VOICE_ENHANCE": "off"}),
                         "aresample=48000")


class ShiftTests(unittest.TestCase):
    def weak(self, n=4):
        return [{"views": 4, "age_days": 4,
                 "published_at": f"2026-12-{20 + i}"} for i in range(n)]

    def test_shift_after_weak_mature_videos(self):
        decision = shift.decide_shift(self.weak(), shift.load_state(
            "/nonexistent/state.json"))
        self.assertTrue(decision["shift"], decision)
        self.assertNotEqual(decision["to"], decision["from"])

    def test_no_shift_when_performing_or_immature(self):
        strong = [{"views": 500, "age_days": 4,
                   "published_at": "2026-12-20"}] * 4
        self.assertFalse(shift.decide_shift(
            strong, {"cluster": "true-crime cold case",
                     "history": []})["shift"])
        young = [{"views": 0, "age_days": 0.5}] * 4
        self.assertFalse(shift.decide_shift(
            young, {"cluster": "true-crime cold case",
                    "history": []})["shift"])

    def test_cooldown_blocks_thrash(self):
        now = dt.datetime(2026, 12, 31, tzinfo=dt.timezone.utc)
        state = {"cluster": "money mystery",
                 "last_shift": "2026-12-30T00:00:00+00:00",
                 "videos_since_shift": 9,
                 "history": [{"to": "money mystery"}]}
        decision = shift.decide_shift(self.weak(), state, now=now)
        self.assertFalse(decision["shift"])
        self.assertIn("cooldown", decision["reason"])

    def test_apply_shift_records_history(self):
        state = shift.apply_shift(
            {"cluster": "true-crime cold case", "history": []},
            {"shift": True, "from": "true-crime cold case",
             "to": "money mystery", "reason": "weak",
             "recent_views_per_day": [1, 1, 1]})
        self.assertEqual(state["cluster"], "money mystery")
        self.assertEqual(len(state["history"]), 1)
        self.assertIn("money mystery", shift.guidance(state))


class ExperimentGateTests(unittest.TestCase):
    def test_gates(self):
        self.assertFalse(viral.experiment_decision(
            1, 100, 1, 10)["act"])                    # too new
        self.assertFalse(viral.experiment_decision(
            5, 3, 1, 10)["act"])                      # too few views
        self.assertFalse(viral.experiment_decision(
            5, 100, 20, 10)["act"])                   # above median
        self.assertFalse(viral.experiment_decision(
            9, 100, 1, 10, changes_count=1,
            days_since_change=2)["act"])               # resting
        self.assertTrue(viral.experiment_decision(
            9, 100, 1, 10)["act"])                    # weak + mature


if __name__ == "__main__":
    unittest.main()
