"""Legitimate SEO/discovery packaging helpers (pure stdlib, testable).

Description order (owner-requested, policy-safe): video detail first,
then timeline/chapters, then sources, then credits + licence, then
hashtags, then the same tags comma-separated without hashtags, then
engaging words. Hashtags are capped (YouTube shows the first three
above the title and ignores ALL hashtags if there are more than 60;
stuffing irrelevant tags also hurts discovery), and every keyword
stays relevant to this exact video. No tricks that violate policy.
"""
import re

import quality

MAX_HASHTAGS = 15
MAX_DESCRIPTION = 4900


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


def _clean(text):
    return str(text or "").replace("<", "").replace(">", "").strip()


def hashtag_block(pack, limit=MAX_HASHTAGS):
    """Relevant hashtags only, capped well under YouTube's 60 limit."""
    raw = list(pack.get("hashtags") or []) + list(pack.get("tags") or [])
    return quality.clean_hashtags(raw, limit=limit)


def comma_tags(pack, limit=20):
    """Same relevant tags, comma-separated, without hashtags."""
    seen, out = set(), []
    for tag in list(pack.get("tags") or []) + list(pack.get("hashtags") or []):
        text = re.sub(r"\s+", " ", _clean(tag).lstrip("#")).strip(" ,")
        key = text.lower()
        if text and key not in seen and len(text) <= 60:
            seen.add(key)
            out.append(text)
        if len(out) >= limit:
            break
    return ", ".join(out)


def engaging_block(pack):
    """Relevant engagement words, not keyword stuffing."""
    topic = _clean(pack.get("topic")) or "this case"
    return (f"Watch till the end — the last evidence changes everything "
            f"about {topic}. What is your theory? Comment below, "
            "subscribe to Case Unclosed for a new unsolved case every "
            "day, and share this with someone who loves true mystery "
            "documentaries.")


def search_intent_block(pack):
    """Search walay sawal: log jo type karte hain, wahi natural
    jumlon mein. Relevant sirf, stuffing nahi."""
    topic = _clean(pack.get("topic"))
    if not topic:
        return ""
    return ("In this video we investigate: what really happened in "
            f"{topic}? Who was involved, what evidence was found, and "
            "why does this case remain unsolved today?")


def build_description(pack, credits=""):
    """Detail -> timeline -> sources -> credits/licence -> hashtags ->
    comma tags -> engaging words. Order preserved under the cap by
    trimming the detail section first, never the credits/licence."""
    pack = pack or {}
    detail = _clean(pack.get("description"))
    sections = []
    intent = search_intent_block(pack)
    if intent and intent[:40].lower() not in detail.lower():
        sections.append(intent)
    chapters = build_chapters(pack.get("scenes", []))
    if chapters:
        sections.append("Timeline / Chapters:\n" + chapters)
    sources = [_clean(s) for s in pack.get("sources", []) if _clean(s)]
    if sources:
        sections.append("Sources:\n"
                        + "\n".join(f"- {s}" for s in sources[:8]))
    if credits:
        sections.append(_clean(credits))
    hashtags = " ".join(hashtag_block(pack))
    if hashtags:
        sections.append(hashtags)
    tags = comma_tags(pack)
    if tags:
        sections.append(tags)
    sections.append(engaging_block(pack))
    tail = "\n\n".join(sections)
    budget = MAX_DESCRIPTION - len(tail) - 2
    if len(detail) > budget:
        detail = detail[:max(0, budget)].rstrip()
    return "\n\n".join(p for p in [detail, tail] if p)[:MAX_DESCRIPTION]


def clip_description(spec, pack, long_id):
    """Shorts description: hook/detail, full-video link, credits-safe
    hashtags (capped), comma tags, engaging line."""
    pack = pack or {}
    part = (f"Part {spec['part']} of {spec['total']}. "
            if spec.get("total", 1) > 1 else "")
    detail = _clean(pack.get("description"))[:500]
    hashtags = quality.clean_hashtags(
        ["Shorts"] + list(pack.get("hashtags") or [])
        + list(pack.get("tags") or []), limit=10)
    if "#Shorts" not in hashtags:
        hashtags = ["#Shorts"] + hashtags[:9]
    parts = [f"{part}{detail}".strip(),
             f"Full documentary: https://youtu.be/{long_id}"
             if long_id else "",
             " ".join(hashtags),
             comma_tags(pack, limit=12),
             "Watch the full story on the channel and comment your "
             "theory — new unsolved cases every day."]
    return "\n\n".join(p for p in parts if p)[:MAX_DESCRIPTION]
