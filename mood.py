"""Mood-matched copyright-free music beds + voice enhancement (pure).

YouTube's Audio Library has no API download, so it is NOT scraped.
Instead each video mood gets a distinct procedural ffmpeg bed (chord
pad + pulse + filtered noise), generated locally: zero licence risk,
recorded in the asset manifest as "procedural". Owner-licensed files
in assets/music/ still win when present. Voice chain: high-pass,
presence EQ, gentle compression, then loudnorm in the mix graph.
All builders are pure strings so they are unit-testable offline.
"""
import os
import re

# freqs = pad chord (Hz), pulse = tremolo rate, cutoff = noise lowpass,
# level = bed volume before ducking. Minor/dark chords for mystery,
# brighter/slower for calm, faster pulse for tension.
MOODS = {
    "suspense": {"freqs": (55.0, 82.4, 110.0, 130.8), "pulse": 0.35,
                 "cutoff": 320, "level": 0.50, "noise": "pink"},
    "dramatic": {"freqs": (49.0, 73.4, 98.0, 146.8), "pulse": 0.18,
                 "cutoff": 420, "level": 0.55, "noise": "pink"},
    "dark":     {"freqs": (41.2, 61.7, 82.4), "pulse": 0.10,
                 "cutoff": 180, "level": 0.50, "noise": "brown"},
    "tense":    {"freqs": (58.3, 87.3, 116.5, 174.6), "pulse": 0.9,
                 "cutoff": 520, "level": 0.45, "noise": "pink"},
    "calm":     {"freqs": (65.4, 98.0, 130.8, 196.0), "pulse": 0.10,
                 "cutoff": 600, "level": 0.38, "noise": "pink"},
    "investigative": {"freqs": (55.0, 110.0, 164.8), "pulse": 0.5,
                      "cutoff": 700, "level": 0.42, "noise": "pink"},
    "hopeful":  {"freqs": (65.4, 130.8, 164.8, 261.6), "pulse": 0.12,
                 "cutoff": 800, "level": 0.40, "noise": "pink"},
}

MOOD_KEYWORDS = (
    ("tense", ("chase", "escape", "deadline", "countdown", "trapped",
               "alarm", "hunt", "pursuit", "race")),
    ("dramatic", ("collapse", "crash", "disaster", "empire", "fall of",
                  "destroyed", "war", "explosion", "sank", "fire")),
    ("dark", ("murder", "killer", "grave", "corpse", "haunted", "curse",
              "death", "dead", "blood", "tomb")),
    ("calm", ("island", "ocean", "lighthouse", "village", "mountain",
              "river", "forest", "quiet", "gentle")),
    ("investigative", ("fraud", "scam", "heist", "bank", "court",
                       "insurance", "detective", "evidence", "files",
                       "records", "investigation")),
    ("hopeful", ("survived", "rescued", "found alive", "returned",
                 "miracle", "saved")),
)


def select_mood(text="", topic="", title="", env=None):
    """Pick a mood from story words; MUSIC_MOOD env overrides. Pure."""
    env = os.environ if env is None else env
    override = str(env.get("MUSIC_MOOD", "")).strip().lower()
    if override in MOODS:
        return override
    haystack = f"{topic} {title} {text}".lower()
    best, best_hits = "suspense", 0
    for mood, words in MOOD_KEYWORDS:
        hits = sum(1 for w in words if w in haystack)
        if hits > best_hits:
            best, best_hits = mood, hits
    return best


def bed_command(mood, seconds, out_path="work/ambient.wav"):
    """ffmpeg argv generating the mood bed. Pure builder, no execution."""
    spec = MOODS.get(mood, MOODS["suspense"])
    seconds = max(1.0, float(seconds))
    args = ["-f", "lavfi", "-i",
            f"anoisesrc=color={spec['noise']}:duration={seconds + 2:.1f}"
            ":sample_rate=48000"]
    for freq in spec["freqs"]:
        args += ["-f", "lavfi", "-i",
                 f"sine=frequency={freq}:duration={seconds + 2:.1f}"
                 ":sample_rate=48000"]
    fade_out = max(seconds - 3, 0)
    parts = [f"[0:a]lowpass=f={spec['cutoff']},volume=0.35[noise]"]
    labels = ["[noise]"]
    for n in range(len(spec["freqs"])):
        parts.append(f"[{n + 1}:a]volume={0.10 / (n + 1):.3f},"
                     f"tremolo=f={max(0.1, spec['pulse'])}:d=0.55[pad{n}]")
        labels.append(f"[pad{n}]")
    parts.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
          f"volume={spec['level']},"
          f"afade=t=in:st=0:d=3,afade=t=out:st={fade_out:.1f}:d=3,"
          "aformat=channel_layouts=stereo[bed]")
    args += ["-filter_complex", ";".join(parts), "-map", "[bed]",
             "-ac", "2", "-ar", "48000", out_path]
    return args


def voice_filter(env=None):
    """Voice enhancement chain (before ducking/loudnorm). Pure.

    VOICE_ENHANCE=off returns a plain format conversion for fallback.
    """
    env = os.environ if env is None else env
    if str(env.get("VOICE_ENHANCE", "on")).lower() == "off":
        return "aresample=48000"
    return ("highpass=f=70,"
            "equalizer=f=250:width_type=o:width=1:g=-2,"
            "equalizer=f=3200:width_type=o:width=1:g=2.5,"
            "equalizer=f=8000:width_type=o:width=1:g=1.5,"
            "acompressor=threshold=-18dB:ratio=3:attack=8:release=180,"
            "aresample=48000")


def mix_graph(voice_label="1:a", music_label="2:a", env=None):
    """Enhanced voice + sidechain-ducked bed + -14 LUFS loudnorm."""
    return (f"[{voice_label}]{voice_filter(env)},asplit=2[voice][key];"
            f"[{music_label}]volume=0.16[bed];"
            "[bed][key]sidechaincompress=threshold=0.02:ratio=8:"
            "attack=80:release=600[ducked];"
            "[voice][ducked]amix=inputs=2:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.5:LRA=11[a]")


def voice_only_graph(voice_label="1:a", env=None):
    return (f"[{voice_label}]{voice_filter(env)},"
            "loudnorm=I=-14:TP=-1.5:LRA=11[a]")
