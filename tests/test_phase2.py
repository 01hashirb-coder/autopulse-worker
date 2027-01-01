import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import assets
import captions
import clips
import fxmotion
import seo

WORDS = [("the", 0.0, 0.3), ("lighthouse", 0.3, 0.9), ("was", 0.9, 1.1),
         ("empty", 1.1, 1.6), ("at", 1.6, 1.8), ("dawn", 1.8, 2.3)]


def pack():
    scenes = []
    for i in range(18):
        scenes.append({
            "narration": (f"In 1900 scene {i} the boat found clue number {i} "
                          "near the door and nobody could say why it was "
                          "there or who had left it behind that night. " * 2),
            "keyword": "lighthouse storm, ocean waves, old door",
            "heading": f"Clue {i}",
            "photo": "Flannan Isles" if i % 5 == 0 else "",
            "start": i * 30,
        })
    return {"topic": "Flannan Isles", "title": "The Lighthouse That Emptied",
            "short_title": "The Empty Lighthouse", "thumb_text": "VANISHED",
            "short_script": " ".join(["word"] * 85),
            "short_keyword": "lighthouse, storm, ocean",
            "description": "A true mystery.", "hashtags": ["mystery"],
            "sources": ["Northern Lighthouse Board records"],
            "scenes": scenes}


class CaptionTests(unittest.TestCase):
    def test_long_karaoke_highlight_and_hook(self):
        ass = captions.build_ass(WORDS, 1920, 1080, hook="Vanished at dawn")
        self.assertIn("PlayResX: 1920", ass)
        self.assertIn(r"\c&H00E5FF&", ass)          # spoken-word highlight
        self.assertIn("VANISHED AT DAWN", ass)      # hook, upper-cased
        self.assertIn(r"\t(0,180,", ass)            # hook pop animation
        self.assertIn(",64\n", ass.replace("\r", ""))  # low long-form margin

    def test_shorts_safe_margin(self):
        ass = captions.build_ass(WORDS, 1080, 1920, hook="Empty")
        self.assertIn("PlayResY: 1920", ass)
        self.assertIn(",520", ass)  # captions above Shorts bottom UI

    def test_minimal_and_env_toggle(self):
        ass = captions.build_ass(WORDS, 1920, 1080, style="minimal")
        self.assertNotIn(r"\c&H00E5FF&", ass)
        self.assertFalse(captions.captions_enabled({"CAPTIONS": "off"}))
        self.assertTrue(captions.captions_enabled({}))
        self.assertEqual(captions.caption_style({"CAPTION_STYLE": "x"}),
                         "karaoke")

    def test_ass_escapes_braces(self):
        ass = captions.build_ass([("{bad}", 0.0, 0.5)], 1920, 1080)
        self.assertNotIn("{bad}", ass)


class ClipPartTests(unittest.TestCase):
    def test_derives_three_distinct_parts(self):
        parts = clips.derive_clip_parts(pack(), 3)
        self.assertEqual(len(parts), 3)
        self.assertEqual([p["part"] for p in parts], [1, 2, 3])
        for part in parts:
            self.assertEqual(part["title"].count("#Shorts"), 1)
            self.assertIn(f"Part {part['part']}/3", part["title"])
            self.assertTrue(40 <= len(part["script"].split()) <= 110)
        scripts = {p["script"] for p in parts}
        self.assertEqual(len(scripts), 3)

    def test_gemini_clip_parts_preferred(self):
        p = pack()
        p["clip_parts"] = [{
            "title": f"Moment {i}", "hook": f"Hook {i}",
            "script": " ".join(["fact"] * 85),
            "keyword": "storm, sea, door", "photo": "",
        } for i in range(3)]
        parts = clips.derive_clip_parts(p, 3)
        self.assertTrue(parts[0]["title"].startswith("Moment 0"))

    def test_zero_and_env(self):
        self.assertEqual(clips.derive_clip_parts(pack(), 0), [])
        self.assertEqual(clips.clips_per_long({"CLIPS_PER_LONG": "5"}), 5)
        self.assertEqual(clips.clips_per_long({"CLIPS_PER_LONG": "x"}), 1)


class SeoTests(unittest.TestCase):
    def test_chapters_valid(self):
        text = seo.build_chapters(pack()["scenes"])
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("0:00 "))
        self.assertGreaterEqual(len(lines), 3)

    def test_chapters_reject_too_few_and_close(self):
        scenes = [{"start": 0, "heading": "A"}, {"start": 5, "heading": "B"}]
        self.assertEqual(seo.build_chapters(scenes), "")

    def test_description_sources_credits_hashtags(self):
        manifest = assets.new_manifest("x")
        assets.add_asset(manifest, "stock_video", "Pixabay",
                         "Pixabay Content License", identifier=1)
        desc = seo.build_description(
            pack(), credits=assets.credits_summary(manifest))
        self.assertIn("Chapters:", desc)
        self.assertIn("Sources:", desc)
        self.assertIn("Pixabay Content License", desc)
        self.assertIn("#mystery", desc)

    def test_pinned_comment_generated(self):
        self.assertIn("Flannan Isles", seo.pinned_comment(pack()))


class AssetManifestTests(unittest.TestCase):
    def test_licence_filtering(self):
        self.assertTrue(assets.is_allowed_licence("Public domain"))
        self.assertTrue(assets.is_allowed_licence("CC0"))
        self.assertTrue(assets.is_allowed_licence("Pixabay Content License"))
        self.assertFalse(assets.is_allowed_licence("CC BY-SA 4.0"))
        self.assertFalse(assets.is_allowed_licence(""))
        self.assertFalse(assets.is_allowed_licence("unknown"))

    def test_manifest_flags_unknown(self):
        manifest = assets.new_manifest("t")
        self.assertTrue(assets.add_asset(
            manifest, "archive_photo", "Wikimedia Commons", "CC0"))
        self.assertFalse(assets.add_asset(
            manifest, "archive_photo", "Wikimedia Commons", "CC BY 4.0"))
        self.assertFalse(assets.manifest_ok(manifest))
        self.assertNotIn("CC BY", assets.credits_summary(manifest))


class FxMotionTests(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(fxmotion.fx_level({}), "light")
        self.assertEqual(fxmotion.fx_level({"FX_LEVEL": "full"}), "full")
        self.assertEqual(fxmotion.fx_level({"FX_LEVEL": "x"}), "light")

    def test_stock_filter_motion_and_off(self):
        light = fxmotion.stock_filter(1920, 1080, 5, "light", seed=0)
        self.assertIn("eval=frame", light)
        self.assertIn("crop=1920:1080", light)
        full = fxmotion.stock_filter(1080, 1920, 5, "full", seed=1)
        self.assertIn("fade=t=in", full)
        off = fxmotion.stock_filter(1920, 1080, 5, "off")
        self.assertNotIn("eval=frame", off)

    def test_still_parallax_and_grade(self):
        filt = fxmotion.still_filter(1080, 1920, 6, "full", zoom_in=True)
        self.assertIn("zoompan", filt)
        self.assertIn("fade=t=out", filt)
        grade = fxmotion.grade_filter(vertical=True,
                                      captions_path="work/subs.ass")
        self.assertIn("vignette", grade)
        self.assertIn("ass=work/subs.ass", grade)
        self.assertNotIn("ass=", fxmotion.grade_filter())


if __name__ == "__main__":
    unittest.main()
