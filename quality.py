"""Pure quality / packaging logic: titles, hashtags, scoring, gate.

No network, no heavy deps: safe to unit-test anywhere.
"""
import re

import registry
import strategy
import viral

GENERIC_PREFIXES = (
    "unsolved mysteries documentary",
    "unsolved mystery documentary",
    "unsolved mysteries",
    "mystery documentary",
    "documentary",
)

FACT_RISK_PHRASES = (
    "scientists proved", "scientists have proven", "100% true",
    "guaranteed", "conspiracy confirmed", "aliens definitely",
    "nobody can explain", "impossible to explain",
)

CLICHE_PHRASES = (
    "you won't believe", "what happened next", "dive into", "delve",
    "buckle up", "shocking truth", "will blow your mind", "in this video",
    "shrouded in mystery", "chilling tale", "stay tuned",
)


def clean_title(title, max_len=90):
    """Strip generic repetitive prefixes and tidy a title."""
    text = re.sub(r"\s+", " ", str(title or "")).strip(" -:|")
    lowered = text.lower()
    for prefix in GENERIC_PREFIXES:
        if lowered.startswith(prefix):
            rest = text[len(prefix):].lstrip(" -:|")
            if len(rest) >= 12:  # only strip if a real title remains
                text = rest
            break
    text = text.replace("<", "").replace(">", "").strip()
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text[:max_len].rstrip(" -:|")


def clean_hashtags(tags, limit=5):
    seen, out = set(), []
    for tag in tags or []:
        word = re.sub(r"[^A-Za-z0-9]", "", str(tag).lstrip("#"))
        key = word.lower()
        if word and key not in seen:
            seen.add(key)
            out.append("#" + word)
        if len(out) >= limit:
            break
    return out


def shorts_title(title, max_len=90):
    """Exactly one #Shorts, no duplicates, sane length."""
    text = re.sub(r"#shorts\b", "", str(title or ""), flags=re.I)
    text = clean_title(text, max_len=max_len - len(" #Shorts"))
    return (text + " #Shorts").strip()


def script_words(pack):
    return sum(len(s.get("narration", "").split()) for s in pack.get("scenes", []))


def score_package(pack, existing_topics=()):
    """Score a long-video pack 0..100 with human-readable issues."""
    issues, score = [], 100
    topic = pack.get("topic", "")
    title = clean_title(pack.get("title", ""))
    scenes = pack.get("scenes", [])
    words = script_words(pack)
    narration = " ".join(s.get("narration", "") for s in scenes).lower()

    duplicate = registry.find_duplicate(topic, list(existing_topics))
    if duplicate:
        issues.append(f"duplicate topic: {duplicate}")
        score -= 45
    if not topic:
        issues.append("missing topic")
        score -= 20
    if len(title) < 25:
        issues.append("title too short/vague")
        score -= 12
    if len(title) > 70:
        issues.append("title long for mobile")
        score -= 6
    if title.isupper() and len(title) > 10:
        issues.append("title all caps")
        score -= 6
    hook = scenes[0].get("narration", "") if scenes else ""
    if len(hook.split()) < 12:
        issues.append("weak/short opening hook")
        score -= 12
    if words < 800:
        issues.append(f"script too short ({words} words)")
        score -= 20
    elif words > 2200:
        issues.append(f"script very long ({words} words)")
        score -= 5
    if len(scenes) < 12:
        issues.append("too few scenes")
        score -= 10
    for phrase in FACT_RISK_PHRASES:
        if phrase in narration or phrase in title.lower():
            issues.append(f"fact-risk phrase: {phrase}")
            score -= 10
    cliches = [p for p in CLICHE_PHRASES if p in narration]
    if cliches:
        issues.append("cliche phrases: " + ", ".join(cliches[:3]))
        score -= min(12, 4 * len(cliches))
    thumb_text = str(pack.get("thumb_text", "")).strip()
    if not (1 <= len(thumb_text.split()) <= 4):
        issues.append("thumbnail text not 1-4 words")
        score -= 10
    if thumb_text and thumb_text.lower() in title.lower():
        issues.append("thumbnail repeats title")
        score -= 5
    if len(pack.get("tags", [])) < 8:
        issues.append("few tags")
        score -= 4
    pack_issues = strategy.packaging_issues(pack)
    issues += pack_issues
    score -= min(12, 4 * len(pack_issues))
    # Phase 5 viral-blocker check: hook/suspense/payoff + impressions.
    blockers = viral.viral_blockers(pack, pack.get("_trend_brief"))
    for blocker in blockers["blockers"]:
        issues.append("viral blocker: " + blocker["message"])
    score -= min(24, sum(10 if b["severity"] == "high" else 5
                         for b in blockers["blockers"]))
    return max(0, min(100, score)), issues


def score_short(pack, existing_topics=()):
    issues, score = [], 100
    duplicate = registry.find_duplicate(pack.get("topic", ""), list(existing_topics))
    if duplicate:
        issues.append(f"duplicate topic: {duplicate}")
        score -= 50
    words = len(str(pack.get("hook", "")).split()) + sum(
        len(b.get("narration", "").split()) for b in pack.get("beats", []))
    if not (60 <= words <= 140):
        issues.append(f"short script {words} words")
        score -= 15
    if len(clean_title(pack.get("title", ""))) < 15:
        issues.append("short title vague")
        score -= 10
    return max(0, min(100, score)), issues


def gate_decision(score, issues, mode="private", min_score=60):
    """Return 'public', 'private' or 'skip'. Weak output never goes public."""
    mode = (mode or "private").lower()
    if mode == "off":
        return "public"
    hard_fail = any(i.startswith("duplicate topic") for i in issues)
    if score >= min_score and not hard_fail:
        return "public"
    return "skip" if mode == "skip" else "private"


def score_thumbnail_metrics(metrics):
    """Score measurable thumbnail traits 0..100.

    metrics: contrast (0..128 stdev), brightness (0..255),
    text_coverage (0..1 fraction of frame), text_height_ratio (0..1).
    """
    score = 0.0
    contrast = float(metrics.get("contrast", 0))
    score += min(40, contrast / 64 * 40)
    brightness = float(metrics.get("brightness", 0))
    score += 20 * max(0.0, 1 - abs(brightness - 110) / 110)
    coverage = float(metrics.get("text_coverage", 0))
    if 0.04 <= coverage <= 0.30:
        score += 25
    elif coverage > 0:
        score += 10
    height = float(metrics.get("text_height_ratio", 0))
    if height >= 0.12:
        score += 15
    elif height > 0:
        score += 15 * height / 0.12
    return round(max(0.0, min(100.0, score)), 1)


def choose_thumbnail_variant(variants):
    """variants: list of dicts with at least 'metrics'. Returns best dict."""
    if not variants:
        return None
    return max(variants, key=lambda v: score_thumbnail_metrics(v.get("metrics", {})))
