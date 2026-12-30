"""Shorts ki editing: highlight captions, hook text, archive photos, zoom."""
import io
import requests
import worker
import visuals

W, H, FPS = 1080, 1920, 30
BANNED = ("you won't believe", "what happened next", "little did", "dive into", "delve", "buckle up",
          "shocking truth", "will blow your mind", "in this video", "have you ever wondered",
          "shrouded in mystery", "chilling tale", "to this day", "stay tuned", "like and subscribe")
AGENT = {"User-Agent": "AutoPulse/1.0 (https://github.com/01hashirb-coder/autopulse-worker)"}


def archive_photo(query):
    """Shared visuals module (long + Shorts ek hi code)."""
    return visuals.archive_photo(query)


def photo_scene(idx, photo, seconds, zoom_in):
    """Shared visuals scene (parallax Ken Burns, FX_LEVEL aware)."""
    visuals.photo_scene(worker.run, idx, photo, seconds, W, H,
                        zoom_in=zoom_in, fps=FPS)


def safe(text):
    return text.replace("{", "").replace("}", "").replace("\\", "").upper()


def captions(words, hook):
    """Animated karaoke captions via shared captions module."""
    import captions as caption_mod
    caption_mod.write_ass("work/subs.ass", words, W, H, hook=hook,
                          style=caption_mod.caption_style())
