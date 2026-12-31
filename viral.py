"""Pre-upload viral-blocker, clip-relevance and Shorts checks (pure).

Phase 5: nothing generic goes in just to fill time. Stock clips must
earn their place against the scene they illustrate; the story must open
with a hook, hold an open loop, re-hook mid-way and pay off near the
end; a Short must prove (ffprobe) that it is truly vertical and short
enough for the Shorts feed before it is uploaded. All pure stdlib so
every rule is unit-testable offline. No view/revenue guarantees: these
checks remove known blockers, they cannot force YouTube to distribute.
"""
import os
import re

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "for",
    "with", "by", "from", "into", "over", "under", "near", "old", "new",
    "dark", "mystery", "mysterious", "video", "footage", "scene",
}
GENERIC_QUERIES = ("dark mystery", "mystery", "dark", "fog", "shadow",
                   "scary", "horror", "abstract", "background")
PREDICTABLE = (
    "in this video", "welcome back", "today we will", "let us begin",
    "as we all know", "the story begins", "once upon a time",
    "in the end everything", "mystery solved", "case closed",
)
OPEN_LOOP = ("but", "yet", "however", "why", "how", "what", "who",
             "nobody", "never", "still", "until", "before", "after",
             "then", "suddenly", "except", "only")
PAYOFF = ("evidence", "record", "report", "found", "shows", "proved",
          "answer", "theory", "explains", "concluded", "discovered",
          "remains", "unknown", "unanswered")


def tokens(text):
    return [t for t in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if len(t) > 2 and t not in STOPWORDS]


def _stem(word):
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if len(word) > 4 and word.endswith(suffix):
            return word[:-len(suffix)]
    return word


def token_set(text):
    return {_stem(t) for t in tokens(text)}


def clip_relevance(query, hit):
    """Score one stock hit 0..100 against the scene search query.

    hit: Pixabay-style dict with tags (and optionally title/user).
    Exact phrase in tags scores highest; covering most query words
    scores well; one vague word or a generic query scores low and is
    rejected by rank_clips instead of filling the scene with filler.
    """
    query_text = str(query or "").lower().strip()
    query_tokens = token_set(query_text)
    if not query_tokens:
        return 0.0
    tags_text = str((hit or {}).get("tags", "")).lower()
    tag_tokens = token_set(tags_text)
    if not tag_tokens:
        return 0.0
    covered = query_tokens & tag_tokens
    coverage = len(covered) / len(query_tokens)
    score = coverage * 70
    if query_text and query_text in tags_text:
        score += 25                      # exact phrase match
    elif len(covered) >= 2:
        score += 10                      # several concrete words match
    if query_text in GENERIC_QUERIES:
        score = min(score, 20.0)         # generic filler never wins
    if len(query_tokens) == 1 and coverage == 1:
        score = min(score, 55.0)         # one word is weak evidence
    return round(min(100.0, score), 1)


def min_clip_score(env=None):
    env = os.environ if env is None else env
    try:
        return max(0.0, min(100.0, float(env.get("CLIP_MIN_RELEVANCE", "34"))))
    except (TypeError, ValueError):
        return 34.0


def rank_clips(query, hits, used=(), env=None, min_score=None):
    """(accepted, rejected): accepted sorted best-first with _relevance."""
    floor = min_clip_score(env) if min_score is None else min_score
    used = set(used or ())
    accepted, rejected = [], []
    for hit in hits or []:
        if not isinstance(hit, dict) or hit.get("id") in used:
            continue
        score = clip_relevance(query, hit)
        row = dict(hit, _relevance=score, _query=str(query or ""))
        (accepted if score >= floor else rejected).append(row)
    accepted.sort(key=lambda h: h["_relevance"], reverse=True)
    rejected.sort(key=lambda h: h["_relevance"], reverse=True)
    return accepted, rejected


def better_queries(keyword, narration="", heading=""):
    """Ordered re-search queries for a scene, most specific first.

    The old generic "dark mystery" fallback is deliberately last and
    labelled, so callers prefer archive photo/map/timeline visuals or a
    concrete re-search over irrelevant filler.
    """
    queries = [q.strip() for q in str(keyword or "").split(",") if q.strip()]
    concrete = []
    for word in tokens(narration):
        if word not in concrete:
            concrete.append(word)
    if heading:
        queries.append(str(heading).strip())
    if len(concrete) >= 2:
        queries.append(" ".join(concrete[:3]))
    seen, out = set(), []
    for q in queries:
        key = q.lower()
        if key and key not in seen and key not in GENERIC_QUERIES:
            seen.add(key)
            out.append(q)
    return out


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(text or ""))
            if s.strip()]


def story_issues(pack):
    """Hook / suspense / payoff blockers in a long-video pack. Pure."""
    issues = []
    scenes = list((pack or {}).get("scenes") or [])
    if not scenes:
        return ["no scenes"]
    first = str(scenes[0].get("narration") or "")
    first_sentence = (_sentences(first) or [""])[0]
    if len(first_sentence.split()) > 28:
        issues.append("slow start: first sentence over 28 words")
    if any(p in first.lower() for p in PREDICTABLE[:6]):
        issues.append("predictable/greeting opening (no hook)")
    if not (re.search(r"\d", first) or "?" in first
            or token_set(first) & set(OPEN_LOOP)):
        issues.append("weak hook: no concrete detail or open question "
                      "in first scene")
    hook_text = str(pack.get("hook") or pack.get("thumb_text") or "")
    if not hook_text.strip():
        issues.append("missing on-screen hook text")
    narration = [str(s.get("narration") or "") for s in scenes]
    whole = " ".join(narration).lower()
    early = " ".join(narration[:2]).lower()
    if "?" not in early and not (token_set(early) & {"why", "how", "who",
                                                     "what"}):
        issues.append("no open loop raised in first two scenes")
    mid = narration[len(narration) // 3: 2 * len(narration) // 3 + 1]
    if mid and not any(token_set(s) & set(OPEN_LOOP) or "?" in s
                       for s in mid):
        issues.append("no mid-video re-hook (suspense drops)")
    tail = " ".join(narration[-3:]).lower()
    if not (token_set(tail) & set(PAYOFF)):
        issues.append("no payoff/evidence beat near the end")
    if any(p in whole for p in PREDICTABLE[6:]):
        issues.append("predictable ending announced early")
    keywords = [str(s.get("keyword") or "").lower() for s in scenes]
    generic = sum(1 for k in keywords
                  if not k or all(q.strip() in GENERIC_QUERIES
                                  for q in k.split(",")))
    if generic:
        issues.append(f"{generic} scene(s) with only generic footage "
                      "keywords (irrelevant-clip risk)")
    first_kw = [k.split(",")[0].strip() for k in keywords if k]
    repeated = len(first_kw) - len(set(first_kw))
    if repeated >= 3:
        issues.append(f"repeated footage searches x{repeated} "
                      "(visual repetition)")
    title_tokens = token_set(pack.get("title", ""))
    thumb_tokens = token_set(pack.get("thumb_text", ""))
    if title_tokens and thumb_tokens and thumb_tokens <= title_tokens:
        issues.append("thumbnail text only repeats title")
    return issues


def impression_proxy(pack, trend_brief=None):
    """Impression potential proxy 0..100 from packaging + demand signals.

    Not real impressions (only YouTube knows those): a pre-upload check
    that topic demand, title curiosity and thumbnail clarity are not
    obviously blocking distribution. Logged in the channel report.
    """
    pack = pack or {}
    brief = trend_brief or {}
    score, reasons = 35.0, []
    title = str(pack.get("title") or "")
    if 40 <= len(title) <= 65:
        score += 15
        reasons.append("title length in mobile sweet spot")
    if "?" in title or re.search(r"\d", title):
        score += 10
        reasons.append("title has question/number curiosity")
    thumb_words = len(str(pack.get("thumb_text") or "").split())
    if 1 <= thumb_words <= 3:
        score += 15
        reasons.append("thumbnail text readable at mobile size")
    topic_tokens = token_set(pack.get("topic", "") + " " + title)
    for group, bonus in (("underserved", 20), ("clusters", 12)):
        hit = next((r for r in brief.get(group, []) or []
                    if token_set(r.get("keyword", "")) & topic_tokens), None)
        if hit:
            score += bonus
            reasons.append(f"demand signal: {group} '{hit.get('keyword')}'")
            break
    if brief.get("sample_size"):
        score += 5
        reasons.append(f"trend sample {brief['sample_size']} videos")
    return {"score": round(min(100.0, score), 1), "reasons": reasons}


def viral_blockers(pack, trend_brief=None):
    """[{severity, code, message}] + score, for the pre-upload gate."""
    blockers = []
    for issue in story_issues(pack):
        severity = "high" if any(w in issue for w in (
            "weak hook", "no open loop", "generic footage")) else "medium"
        blockers.append({"severity": severity, "code": "story",
                         "message": issue})
    proxy = impression_proxy(pack, trend_brief)
    if proxy["score"] < 50:
        blockers.append({"severity": "high", "code": "impressions",
                         "message": f"low impression proxy "
                                    f"{proxy['score']}/100 "
                                    f"({'; '.join(proxy['reasons']) or 'no demand signal'})"})
    penalty = sum(12 if b["severity"] == "high" else 6 for b in blockers)
    return {"score": max(0, 100 - penalty), "blockers": blockers,
            "impression_proxy": proxy}


def validate_short(width, height, duration_seconds, env=None):
    """True-Shorts gate: vertical (or square) + duration within limit.

    Returns {ok, issues, fix}. A horizontal or over-long file must be
    fixed or skipped, never uploaded hoping #Shorts will save it.
    """
    env = os.environ if env is None else env
    try:
        max_seconds = float(env.get("SHORT_MAX_SECONDS", "180"))
    except (TypeError, ValueError):
        max_seconds = 180.0
    issues = []
    try:
        width, height = int(width), int(height)
        duration_seconds = float(duration_seconds)
    except (TypeError, ValueError):
        return {"ok": False, "issues": ["unreadable dimensions/duration"],
                "fix": "re-render and ffprobe again"}
    if width <= 0 or height <= 0:
        issues.append("missing dimensions")
    elif width > height:
        issues.append(f"horizontal {width}x{height} (not a Short)")
    if duration_seconds <= 0:
        issues.append("missing duration")
    elif duration_seconds > max_seconds:
        issues.append(f"too long for Shorts feed: "
                      f"{duration_seconds:.0f}s > {max_seconds:.0f}s")
    fix = ""
    if any("horizontal" in i for i in issues):
        fix = "re-render vertical 1080x1920"
    elif issues:
        fix = "trim/re-render shorter"
    return {"ok": not issues, "issues": issues, "fix": fix,
            "width": width, "height": height,
            "duration": duration_seconds}


def probe_short(probe):
    """Validate from an ffprobe JSON dict (pure parsing)."""
    streams = (probe or {}).get("streams") or []
    video = next((s for s in streams
                  if s.get("codec_type") == "video"), {})
    duration = (probe or {}).get("format", {}).get("duration")
    if duration is None:
        duration = video.get("duration")
    return validate_short(video.get("width"), video.get("height"), duration)


def experiment_decision(age_days, views, score, median_score,
                        changes_count=0, days_since_change=None,
                        impressions=None, env=None):
    """Auditor experiment gate: data first, one variable, no spam.

    Rechecks may run every 30 minutes, but a title/thumbnail change
    needs mature data and rest time; deleting/re-uploading is never
    part of this (reused/spam policy risk).
    """
    env = os.environ if env is None else env

    def _num(name, default):
        try:
            return float(env.get(name, default))
        except (TypeError, ValueError):
            return float(default)

    min_age = _num("AUDIT_MIN_AGE_DAYS", 2)
    min_views = _num("AUDIT_MIN_VIEWS", 10)
    wait_days = _num("AUDIT_WAIT_DAYS", 7)
    max_changes = int(_num("AUDIT_MAX_CHANGES", 3))
    min_impressions = _num("AUDIT_MIN_IMPRESSIONS", 200)
    if changes_count >= max_changes:
        return {"act": False, "reason": "max experiments reached"}
    if age_days < min_age:
        return {"act": False, "reason": "too new, data immature"}
    if days_since_change is not None and days_since_change < wait_days:
        return {"act": False, "reason": "resting after last change"}
    if impressions is not None and impressions < min_impressions \
            and age_days < wait_days:
        return {"act": False,
                "reason": f"only {impressions:.0f} impressions, "
                          "not enough to judge packaging"}
    if views < min_views and age_days < wait_days:
        return {"act": False, "reason": "too few views to judge yet"}
    if median_score and score >= median_score:
        return {"act": False, "reason": "at/above channel median"}
    return {"act": True,
            "reason": "weak vs median with enough mature data; "
                      "change ONE variable (thumbnail or title)"}
