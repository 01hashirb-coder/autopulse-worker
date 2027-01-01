"""Long documentary -> multiple vertical Shorts parts (pure, testable).

Prefers Gemini's clip_parts when present and valid; otherwise derives
parts from the strongest distinct scenes (+ the pack's short_script as
Part 1). Each part is standalone: own hook, own title with Part n/total,
exactly one #Shorts, and a link back to the full video at upload time.
"""
import os
import re

import quality

CLOSING = "The full story is on the channel."


def clips_per_long(env=None):
    env = os.environ if env is None else env
    try:
        # daily upload limit ki wajah se default 1: kam uploads, zyada quality signal
        return max(0, min(10, int(env.get("CLIPS_PER_LONG", "1"))))
    except (TypeError, ValueError):
        return 1


def _words(text):
    return str(text or "").split()


def _trim_script(text, max_words=95):
    words = _words(text)
    if len(words) <= max_words:
        script = " ".join(words)
    else:
        script = " ".join(words[:max_words]).rstrip(",;:") + "."
    if CLOSING.lower() not in script.lower() and len(_words(script)) <= 100:
        script = script.rstrip() + " " + CLOSING
    return script


def _scene_score(scene):
    text = str(scene.get("narration") or "")
    score = min(len(_words(text)), 90)
    score += 12 * len(re.findall(r"\d", text))          # concrete numbers
    score += 20 if "?" in text else 0                    # open question
    score += 8 if scene.get("photo") else 0              # real visual
    score += 6 if scene.get("heading") else 0
    return score


def _part_title(base, part, total):
    base = quality.clean_title(base or "The Untold Story", max_len=70)
    suffix = f" (Part {part}/{total})" if total > 1 else ""
    return quality.shorts_title(base + suffix)


def _valid_gemini_parts(pack, count):
    parts = pack.get("clip_parts") or []
    valid = []
    for part in parts:
        if not isinstance(part, dict):
            continue
        script = str(part.get("script") or "").strip()
        if 40 <= len(_words(script)) <= 140 and part.get("keyword"):
            valid.append(part)
    return valid[:count] if len(valid) >= 1 else []


def derive_clip_parts(pack, count=3):
    """Return [{part,total,title,hook,script,keyword,photo}, ...]."""
    count = max(0, int(count))
    if count == 0:
        return []
    gemini = _valid_gemini_parts(pack, count)
    specs = []
    if len(gemini) >= count:
        for part in gemini:
            specs.append({
                "title": part.get("title") or pack.get("short_title"),
                "hook": part.get("hook") or part.get("title") or "Part",
                "script": _trim_script(part["script"]),
                "keyword": part["keyword"],
                "photo": part.get("photo", ""),
            })
    else:
        scenes = list(pack.get("scenes") or [])
        # Strongest scenes, kept apart so parts feel distinct, story order.
        ranked = sorted(range(len(scenes)),
                        key=lambda i: _scene_score(scenes[i]), reverse=True)
        chosen = []
        for idx in ranked:
            if all(abs(idx - c) >= 3 for c in chosen):
                chosen.append(idx)
            if len(chosen) >= count:
                break
        for idx in ranked:  # top up if separation starved the list
            if len(chosen) >= count:
                break
            if idx not in chosen:
                chosen.append(idx)
        chosen.sort()
        if pack.get("short_script") and count >= 1:
            specs.append({
                "title": pack.get("short_title") or pack.get("title"),
                "hook": pack.get("thumb_text") or "Watch this",
                "script": _trim_script(pack["short_script"]),
                "keyword": pack.get("short_keyword") or "dark mystery",
                "photo": "",
            })
            chosen = chosen[:count - 1]
        for idx in chosen:
            scene = scenes[idx]
            heading = scene.get("heading") or ""
            base = pack.get("short_title") or pack.get("title") or ""
            title = f"{base}: {heading}" if base and heading \
                and heading.lower() not in base.lower() else (base or heading)
            specs.append({
                "title": title,
                "hook": scene.get("heading") or pack.get("thumb_text") or "Part",
                "script": _trim_script(scene.get("narration")),
                "keyword": scene.get("keyword") or "dark mystery",
                "photo": scene.get("photo", ""),
            })
        specs = specs[:count]
    total = len(specs)
    for n, spec in enumerate(specs, 1):
        spec["part"] = n
        spec["total"] = total
        spec["title"] = _part_title(spec.get("title"), n, total)
        spec["hook"] = " ".join(_words(spec.get("hook"))[:5]) or f"Part {n}"
    return specs
