"""Trend intelligence: analyse the niche, package legitimately.

Pure stdlib analysis over normalised video dicts, plus a thin YouTube
Data API layer (existing API key only, no scraping, no new services).

A normalised video dict looks like:
    {"id", "title", "description", "tags", "views", "likes",
     "published_at" (ISO), "channel_id", "channel_title"}

The point is packaging, not copying: which tags/patterns/phrases the
niche rewards, which are saturated, and which angles look underserved.
Irrelevant trending tags are filtered out by relevance — stuffing them
in hurts discovery and looks spammy.
"""
import datetime as dt
import json
import os
import re
import statistics
from collections import Counter, defaultdict

CACHE_FILE = "trend_cache.json"
DEFAULT_TTL_HOURS = 12

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "for",
    "with", "from", "by", "is", "was", "were", "are", "be", "this",
    "that", "it", "its", "as", "into", "after", "before", "over",
    "under", "about", "how", "why", "what", "when", "who", "did",
    "does", "do", "you", "your", "he", "she", "they", "his", "her",
    "their", "him", "them", "we", "our", "i", "my", "me", "not", "no",
    "but", "if", "so", "than", "then", "there", "here", "all", "one",
    "two", "new", "full", "video", "documentary", "episode", "part",
}

POWER_WORDS = (
    "vanished", "disappeared", "missing", "never", "nobody", "secret",
    "hidden", "strange", "bizarre", "terrifying", "chilling", "dark",
    "final", "last", "lost", "found", "dead", "death", "killer",
    "murder", "mystery", "unsolved", "impossible", "forbidden",
    "warning", "truth", "evidence", "clue", "trapped", "alone",
    "midnight", "ghost", "haunted", "cursed", "abandoned",
)

# Phrases that signal template/cliche packaging in this niche.
SATURATED_PHRASES = (
    "you won't believe", "what happened next", "shocking truth",
    "will blow your mind", "shrouded in mystery", "chilling tale",
    "to this day", "dive into", "delve into", "buckle up",
    "unsolved mysteries documentary", "mystery documentary",
)


def _now(now=None):
    return now or dt.datetime.now(dt.timezone.utc)


def _parse_date(value):
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def words(text):
    return re.findall(r"[a-z0-9']+", str(text or "").lower())


def content_words(text):
    return [w.strip("'") for w in words(text)
            if w.strip("'") not in STOPWORDS and len(w.strip("'")) > 2]


def _stem(word):
    return word[:-1] if word.endswith("s") and len(word) > 3 else word


def token_set(text):
    return {_stem(w) for w in content_words(text)}


# ---------------------------------------------------------------- views
def views_per_day(video, now=None):
    born = _parse_date(video.get("published_at"))
    views = float(video.get("views") or 0)
    if not born:
        return views
    age = max((_now(now) - born).total_seconds() / 86400, 0.25)
    return round(views / age, 2)


def outlier_scores(videos, now=None):
    """Views/day vs niche median (and channel median when known)."""
    rows = []
    rates = [views_per_day(v, now) for v in videos or []]
    median = statistics.median(rates) if rates else 0
    by_channel = defaultdict(list)
    for v, rate in zip(videos or [], rates):
        if v.get("channel_id"):
            by_channel[v["channel_id"]].append(rate)
    channel_median = {c: statistics.median(r) for c, r in by_channel.items()
                      if len(r) >= 3}
    for v, rate in zip(videos or [], rates):
        base = channel_median.get(v.get("channel_id"), median)
        ratio = round(rate / base, 2) if base else 0.0
        rows.append({"id": v.get("id", ""), "title": v.get("title", ""),
                     "views": int(v.get("views") or 0),
                     "views_per_day": rate, "outlier_ratio": ratio,
                     "is_outlier": ratio >= 3.0})
    return sorted(rows, key=lambda r: r["outlier_ratio"], reverse=True)


# ------------------------------------------------------------------ tags
def normalize_tag(tag):
    text = re.sub(r"\s+", " ", str(tag or "").replace("<", "")
                  .replace(">", "").lstrip("#")).strip().lower()
    return text[:100].strip()


def extract_tags(videos, top_n=25, now=None):
    """Frequent niche tags, weighted by how well their videos perform."""
    scores = {r["id"]: r["outlier_ratio"] for r in outlier_scores(videos, now)}
    freq, weight = Counter(), Counter()
    for v in videos or []:
        seen = set()
        for raw in v.get("tags") or []:
            tag = normalize_tag(raw)
            if tag and tag not in seen:
                seen.add(tag)
                freq[tag] += 1
                weight[tag] += 1 + min(scores.get(v.get("id", ""), 0), 10)
    ranked = sorted(freq, key=lambda t: (weight[t], freq[t]), reverse=True)
    return [{"tag": t, "count": freq[t], "score": round(weight[t], 2)}
            for t in ranked[:top_n]]


def tag_relevance(tag, topic="", title="", niche=""):
    """0..1: does this tag actually belong to this video?"""
    tag_tokens = token_set(tag)
    if not tag_tokens:
        return 0.0
    context = token_set(topic) | token_set(title) | token_set(niche)
    if not context:
        return 0.0
    return round(len(tag_tokens & context) / len(tag_tokens), 3)


def recommend_tags(pack_tags, trend_tags, topic="", title="", niche="",
                   max_tags=15, max_chars=450, min_relevance=0.34):
    """Pack tags first, then relevant trend tags. No tag stuffing.

    Enforces YouTube-style limits: per-tag length, total character
    budget (tags + separators/quotes), count, case-insensitive dedupe.
    """
    out, seen, size = [], set(), 0

    def add(raw):
        nonlocal size
        tag = normalize_tag(raw)
        if not tag or tag in seen or len(out) >= max_tags:
            return False
        cost = len(tag) + 3
        if size + cost > max_chars:
            return False
        seen.add(tag)
        out.append(tag)
        size += cost
        return True

    for tag in pack_tags or []:
        add(tag)
    candidates = []
    for item in trend_tags or []:
        tag = item.get("tag") if isinstance(item, dict) else item
        score = item.get("score", 1) if isinstance(item, dict) else 1
        rel = tag_relevance(tag, topic, title, niche)
        if rel >= min_relevance:
            candidates.append((rel, score, tag))
    for _rel, _score, tag in sorted(candidates, reverse=True):
        add(tag)
    return out


# -------------------------------------------------------------- patterns
def _ngrams(tokens, n):
    return [" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)]


def title_patterns(videos):
    titles = [str(v.get("title") or "") for v in videos or [] if v.get("title")]
    if not titles:
        return {}
    n = len(titles)
    lengths = [len(t) for t in titles]
    word_counts = [len(t.split()) for t in titles]
    power = Counter()
    phrases = Counter()
    starters = Counter()
    for title in titles:
        low = title.lower()
        for word in POWER_WORDS:
            if re.search(r"\b" + re.escape(word) + r"\b", low):
                power[word] += 1
        tokens = content_words(title)
        phrases.update(set(_ngrams(tokens, 2)))
        if tokens:
            starters[tokens[0]] += 1
    pct = lambda hits: round(100 * hits / n)
    return {
        "sample": n,
        "median_title_chars": int(statistics.median(lengths)),
        "median_title_words": int(statistics.median(word_counts)),
        "question_pct": pct(sum("?" in t for t in titles)),
        "number_pct": pct(sum(bool(re.search(r"\d", t)) for t in titles)),
        "colon_pct": pct(sum(":" in t for t in titles)),
        "bracket_pct": pct(sum(bool(re.search(r"[\[\(]", t)) for t in titles)),
        "power_words": [w for w, _ in power.most_common(8)],
        "common_phrases": [p for p, c in phrases.most_common(10) if c >= 2],
        "common_starters": [w for w, c in starters.most_common(5) if c >= 2],
    }


def hook_phrases(videos, top_n=10):
    """Recurring title/description-opening phrases + saturated cliches."""
    phrases = Counter()
    saturated = Counter()
    for v in videos or []:
        title = str(v.get("title") or "")
        opening = re.split(r"[.!?\n]", str(v.get("description") or ""))[0]
        for text in (title, opening):
            phrases.update(set(_ngrams(content_words(text), 3)))
            low = text.lower()
            for phrase in SATURATED_PHRASES:
                if phrase in low:
                    saturated[phrase] += 1
    return {
        "phrases": [p for p, c in phrases.most_common(top_n) if c >= 2],
        "saturated": [p for p, _ in saturated.most_common()],
    }


def topic_clusters(videos, top_n=8):
    """Keyword clusters: token -> how many videos, best views/day."""
    clusters = {}
    for v in videos or []:
        rate = views_per_day(v)
        for token in token_set(v.get("title")):
            row = clusters.setdefault(token, {"keyword": token, "videos": 0,
                                              "best_views_per_day": 0})
            row["videos"] += 1
            row["best_views_per_day"] = max(row["best_views_per_day"], rate)
    ranked = sorted(clusters.values(),
                    key=lambda r: (r["videos"], r["best_views_per_day"]),
                    reverse=True)
    return ranked[:top_n]


def underserved_angles(videos, top_n=5):
    """High-performing but rarely-covered keywords = angle headroom."""
    clusters = topic_clusters(videos, top_n=60)
    rates = [views_per_day(v) for v in videos or []]
    median = statistics.median(rates) if rates else 0
    angles = [c for c in clusters
              if c["videos"] <= 2 and median
              and c["best_views_per_day"] >= 2 * median]
    angles.sort(key=lambda c: c["best_views_per_day"], reverse=True)
    return angles[:top_n]


# ----------------------------------------------------------------- brief
def analyse(videos, niche="", now=None):
    videos = [v for v in videos or [] if v.get("title")]
    if not videos:
        return {}
    outliers = outlier_scores(videos, now)
    return {
        "niche": niche,
        "generated_at": _now(now).isoformat(),
        "sample_size": len(videos),
        "top_tags": extract_tags(videos, now=now),
        "title_patterns": title_patterns(videos),
        "hooks": hook_phrases(videos),
        "clusters": topic_clusters(videos),
        "underserved": underserved_angles(videos),
        "outliers": [r for r in outliers if r["is_outlier"]][:5],
        "top_videos": outliers[:5],
    }


def format_brief(brief):
    """Compact prompt text. Empty string when there is no usable brief."""
    if not brief or not brief.get("sample_size"):
        return ""
    p = brief.get("title_patterns") or {}
    tags = [t["tag"] for t in brief.get("top_tags", [])[:15]]
    lines = [
        f"TREND BRIEF (analysed {brief['sample_size']} niche videos; "
        "learn packaging, never copy titles/topics):",
        f"- Tags the niche rewards (use only ones relevant to YOUR "
        f"topic; irrelevant trending tags hurt): {tags}",
        f"- Winning title shape: median {p.get('median_title_chars')} chars / "
        f"{p.get('median_title_words')} words; question {p.get('question_pct')}%, "
        f"number/date {p.get('number_pct')}%, colon {p.get('colon_pct')}%.",
        f"- Power words that recur in winners: {p.get('power_words')}",
        f"- Recurring phrases: {p.get('common_phrases')}",
    ]
    saturated = (brief.get("hooks") or {}).get("saturated") or []
    if saturated:
        lines.append(f"- Saturated/cliche, avoid: {saturated}")
    if brief.get("underserved"):
        lines.append("- Underserved angles (strong views, few videos): "
                     f"{[a['keyword'] for a in brief['underserved']]}")
    if brief.get("outliers"):
        lines.append("- Outlier videos (views/day far above niche median; "
                     "study the angle, do not copy): "
                     f"{[(o['title'], o['views_per_day']) for o in brief['outliers']]}")
    return "\n".join(lines)


def snapshot(brief, used_tags=(), title=""):
    """Compact per-video record so learning can see what was used."""
    if not brief:
        return {}
    p = brief.get("title_patterns") or {}
    return {
        "niche": brief.get("niche", ""),
        "brief_generated_at": brief.get("generated_at", ""),
        "sample_size": brief.get("sample_size", 0),
        "top_tags": [t["tag"] for t in brief.get("top_tags", [])[:10]],
        "used_tags": list(used_tags or []),
        "title": title,
        "title_has_question": "?" in (title or ""),
        "title_has_number": bool(re.search(r"\d", title or "")),
        "median_title_chars": p.get("median_title_chars"),
        "power_words": p.get("power_words", [])[:5],
    }


# ----------------------------------------------------------------- cache
def _cache_key(niche):
    return re.sub(r"\s+", " ", str(niche or "").lower()).strip()


def load_cache(path=CACHE_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def cache_fresh(entry, ttl_hours=DEFAULT_TTL_HOURS, now=None):
    if not entry:
        return False
    generated = _parse_date(entry.get("generated_at"))
    if not generated:
        return False
    age_hours = (_now(now) - generated).total_seconds() / 3600
    return 0 <= age_hours <= float(ttl_hours)


def ttl_from_env(env=None):
    env = os.environ if env is None else env
    try:
        return max(0.0, float(env.get("TREND_CACHE_HOURS",
                                      DEFAULT_TTL_HOURS)))
    except (TypeError, ValueError):
        return float(DEFAULT_TTL_HOURS)


def get_trend_brief(niche, fetch_fn=None, cache_path=CACHE_FILE,
                    ttl_hours=None, now=None):
    """Cached brief; fetch_fn(niche)->videos only on cache miss/expiry.

    Falls back to a stale cache, then to {} — never raises, so callers
    keep their previous behaviour when the API is unavailable.
    """
    ttl = ttl_from_env() if ttl_hours is None else ttl_hours
    cache = load_cache(cache_path)
    entry = cache.get(_cache_key(niche))
    if cache_fresh(entry, ttl, now):
        return entry
    if fetch_fn is not None:
        try:
            brief = analyse(fetch_fn(niche) or [], niche=niche, now=now)
        except Exception as e:
            print(f"[WARN] Trend fetch failed: {type(e).__name__}")
            brief = {}
        if brief:
            cache[_cache_key(niche)] = brief
            try:
                with open(cache_path, "w", encoding="utf-8") as f:
                    json.dump(cache, f, indent=1, ensure_ascii=False)
            except OSError as e:
                print(f"[WARN] Trend cache save failed: {type(e).__name__}")
            return brief
    return entry or {}


# --------------------------------------------------------------- API layer
def normalize_video(item):
    sn = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    return {
        "id": item.get("id", ""),
        "title": sn.get("title", ""),
        "description": sn.get("description", ""),
        "tags": sn.get("tags") or [],
        "views": int(stats.get("viewCount") or 0),
        "likes": int(stats.get("likeCount") or 0),
        "published_at": sn.get("publishedAt", ""),
        "channel_id": sn.get("channelId", ""),
        "channel_title": sn.get("channelTitle", ""),
    }


def fetch_trending_videos(yt, niche, days=14, max_results=25, now=None):
    """One search.list (100 quota units) + one videos.list (1 unit).

    Cached by get_trend_brief, so the day's runs share one fetch.
    """
    since = _now(now) - dt.timedelta(days=days)
    res = yt.search().list(
        part="id", q=niche, type="video", order="viewCount",
        publishedAfter=since.strftime("%Y-%m-%dT%H:%M:%SZ"),
        relevanceLanguage="en", maxResults=max_results).execute()
    ids = [i["id"]["videoId"] for i in res.get("items", [])
           if (i.get("id") or {}).get("videoId")]
    if not ids:
        return []
    items = yt.videos().list(part="snippet,statistics",
                             id=",".join(ids)).execute().get("items", [])
    return [normalize_video(v) for v in items]
