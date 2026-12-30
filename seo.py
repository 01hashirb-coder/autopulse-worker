"""Legitimate SEO/discovery packaging helpers (pure stdlib, testable).

No tricks that violate YouTube policy: clear titles, valid chapters,
honest description with sources/credits, tags/hashtags, and a pinned
comment text saved for the owner (the API cannot pin comments).
"""
import re

import quality


def _stamp(seconds):
    seconds = max(0, int(seconds))
    if seconds >= 3600:
        return f"{seconds // 3600}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


def build_chapters(scenes, min_gap=10):
    """Valid YouTube chapters: first at 0:00, increasing, >=10s apart,
    at least 3 chapters or none (YouTube ignores invalid chapter lists)."""
    chapters, last = [], -min_gap
    for scene in scenes or []:
        start = scene.get("start")
        if start is None:
            continue
        start = int(start)
        heading = re.sub(r"\s+", " ", str(scene.get("heading") or "")).strip()
        heading = heading.replace("<", "").replace(">", "")[:60] or "Next"
        if not chapters:
            chapters.append((0, heading))
            last = 0
        elif start - last >= min_gap:
            chapters.append((start, heading))
            last = start
    if len(chapters) < 3:
        return ""
    return "\n".join(f"{_stamp(s)} {h}" for s, h in chapters)


def pinned_comment(pack):
    """Engagement question saved to state; owner pins it in Studio."""
    text = str(pack.get("pinned_comment") or "").strip()
    if text:
        return text[:500]
    topic = str(pack.get("topic") or "this case").strip()
    return (f"What do you think really happened in {topic}? "
            "Tell me your theory in the comments — the most interesting "
            "one gets featured in a future video. 👇")[:500]


def build_description(pack, credits=""):
    clean = lambda s: str(s or "").replace("<", "").replace(">", "").strip()
    parts = [clean(pack.get("description"))]
    chapters = build_chapters(pack.get("scenes", []))
    if chapters:
        parts.append("Chapters:\n" + chapters)
    sources = [clean(s) for s in pack.get("sources", []) if clean(s)]
    if sources:
        parts.append("Sources:\n" + "\n".join(f"- {s}" for s in sources[:8]))
    if credits:
        parts.append(credits)
    hashtags = " ".join(quality.clean_hashtags(pack.get("hashtags", [])))
    if hashtags:
        parts.append(hashtags)
    return "\n\n".join(p for p in parts if p)[:4900]


def clip_description(spec, pack, long_id):
    part = f"Part {spec['part']} of {spec['total']}. "
    return (f"{part}Full documentary: https://youtu.be/{long_id}\n\n"
            f"{str(pack.get('description') or '')[:600]}\n\n"
            "#Shorts #mystery #unsolved")[:4900]
