"""Animated word-by-word captions (ASS), shared by long videos and Shorts.

Pure stdlib: build_ass() takes word timings [(word, start, end), ...] and
returns ASS text. Trending style: a few words on screen, the spoken word
highlighted yellow and slightly larger, hook text pops in at the start.
Long-form captions sit low and small; Shorts captions sit above the
YouTube Shorts UI (title/buttons at the bottom).
"""
import os

STYLES = ("karaoke", "bold", "minimal")


def captions_enabled(env=None):
    env = os.environ if env is None else env
    return str(env.get("CAPTIONS", "on")).lower() not in ("off", "0", "false", "no")


def caption_style(env=None):
    env = os.environ if env is None else env
    style = str(env.get("CAPTION_STYLE", "karaoke")).lower()
    return style if style in STYLES else "karaoke"


def safe(text):
    return str(text or "").replace("{", "").replace("}", "").replace("\\", "").upper()


def ts(sec):
    sec = max(0.0, float(sec))
    cs = int(sec * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _layout(width, height):
    vertical = height > width
    if vertical:  # Shorts: above bottom UI, big readable words
        return {"vertical": True, "font": 82, "hook_font": 96, "group": 3,
                "margin_v": 520, "hook_margin_v": 260, "margin_lr": 90,
                "outline": 7}
    # Long form: low, compact, never covers the frame
    return {"vertical": False, "font": 54, "hook_font": 72, "group": 5,
            "margin_v": 64, "hook_margin_v": 60, "margin_lr": 160,
            "outline": 4}


def build_ass(words, width, height, hook=None, style="karaoke"):
    """Return ASS subtitle text with per-word highlight animation."""
    lay = _layout(width, height)
    style = style if style in STYLES else "karaoke"
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: C,DejaVu Sans,{lay['font']},&H00FFFFFF,&H00000000,&H80000000,-1,1,{lay['outline']},2,2,{lay['margin_lr']},{lay['margin_lr']},{lay['margin_v']}
Style: K,DejaVu Sans,{lay['hook_font']},&H00FFFFFF,&H000A0AC8,&H00000000,-1,3,18,0,8,{lay['margin_lr']},{lay['margin_lr']},{lay['hook_margin_v']}

[Events]
Format: Layer, Start, End, Style, Text
"""
    lines = []
    if hook:
        lines.append(
            f"Dialogue: 1,{ts(0)},{ts(2.5)},K,"
            f"{{\\fscx70\\fscy70\\t(0,180,\\fscx100\\fscy100)\\fad(0,200)}}"
            f"{safe(hook)}")
    words = [(w, float(a), float(b)) for w, a, b in words if str(w).strip()]
    group_size = lay["group"] if style != "minimal" else lay["group"] + 2
    for i in range(0, len(words), group_size):
        group = words[i:i + group_size]
        nxt = words[i + group_size][1] if i + group_size < len(words) \
            else group[-1][2] + 0.3
        for j, (_w, start, _end) in enumerate(group):
            stop = group[j + 1][1] if j + 1 < len(group) else min(nxt, group[-1][2] + 0.3)
            if stop <= start:
                stop = start + 0.1
            if style == "minimal":
                if j:  # one event per group, no per-word highlight
                    continue
                text = " ".join(safe(w[0]) for w in group)
                lines.append(f"Dialogue: 0,{ts(start)},{ts(nxt)},C,"
                             f"{{\\fad(80,80)}}{text}")
                continue
            highlight = r"{\c&H00E5FF&\fscx112\fscy112}" if style == "karaoke" \
                else r"{\c&H0000D7FF&\fscx118\fscy118}"
            text = " ".join(
                f"{highlight}{safe(w[0])}{{\\r}}" if k == j else safe(w[0])
                for k, w in enumerate(group))
            lines.append(f"Dialogue: 0,{ts(start)},{ts(stop)},C,"
                         f"{{\\fad(40,40)}}{text}")
    return head + "\n".join(lines) + "\n"


def write_ass(path, words, width, height, hook=None, style="karaoke"):
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_ass(words, width, height, hook=hook, style=style))
    return path
