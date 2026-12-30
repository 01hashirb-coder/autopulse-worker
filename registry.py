"""Unified topic registry shared by long videos and Shorts.

Pure stdlib module: safe to unit-test without network or heavy deps.
Reads the legacy state files (used_topics.json, shorts.json) plus the new
registry.json, and never discards legacy entries.
"""
import json
import os
import re
import unicodedata

REGISTRY = "registry.json"
LEGACY_TOPICS = "used_topics.json"
LEGACY_SHORTS = "shorts.json"

STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "at", "to", "for",
    "mystery", "mysteries", "unsolved", "case", "story", "disappearance",
    "vanishing", "documentary", "explained", "what", "happened",
}

# Different names for the same case. Keys/values are normalized phrases.
ALIASES = {
    "eilean mor": "flannan isles",
    "flannan isle": "flannan isles",
    "flannan island": "flannan isles",
    "ghost lighthouse": "flannan isles",
    "isdal woman": "isdal woman",
    "somerton man": "somerton man",
    "tamam shud": "somerton man",
    "dyatlov pass": "dyatlov pass",
    "yuba county five": "yuba county five",
    "lead masks": "lead masks vintem hill",
    "vintem hill": "lead masks vintem hill",
    "flight 19": "flight 19",
    "hinterkaifeck": "hinterkaifeck",
    "lars mittank": "lars mittank",
    "brian shaffer": "brian shaffer",
}


def normalize(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def canonical(text):
    """Replace known aliases with one canonical phrase."""
    norm = normalize(text)
    for alias in sorted(ALIASES, key=len, reverse=True):
        if alias in norm:
            norm = norm.replace(alias, ALIASES[alias])
    return norm


def tokens(text):
    return {t for t in canonical(text).split() if t not in STOPWORDS and len(t) > 1}


def similarity(a, b):
    """0..1 similarity: max of Jaccard and containment of the smaller set."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 1.0 if canonical(a) and canonical(a) == canonical(b) else 0.0
    inter = len(ta & tb)
    if not inter:
        return 0.0
    jaccard = inter / len(ta | tb)
    containment = inter / min(len(ta), len(tb))
    return max(jaccard, containment * 0.9)


def find_duplicate(topic, existing, threshold=0.55):
    """Return the existing topic that duplicates `topic`, else None."""
    best, best_score = None, 0.0
    for other in existing or []:
        score = similarity(topic, other)
        if score > best_score:
            best, best_score = other, score
    return best if best_score >= threshold else None


def is_duplicate(topic, existing, threshold=0.55):
    return find_duplicate(topic, existing, threshold) is not None


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def load_topics(base="."):
    """All known topics from registry.json + legacy files, de-duplicated."""
    topics = []

    def add(topic):
        if topic and not is_duplicate(topic, topics, threshold=0.9):
            topics.append(str(topic))

    data = _load_json(os.path.join(base, REGISTRY), {})
    for entry in data.get("topics", []) if isinstance(data, dict) else []:
        add(entry.get("topic") if isinstance(entry, dict) else entry)
    for topic in _load_json(os.path.join(base, LEGACY_TOPICS), []):
        add(topic)
    shorts = _load_json(os.path.join(base, LEGACY_SHORTS), {})
    if isinstance(shorts, dict):
        for row in shorts.values():
            if isinstance(row, dict):
                add(row.get("topic"))
    return topics


def record_topic(topic, video_id="", kind="long", base=".", extra=None):
    """Append a topic to registry.json (legacy files are left untouched).

    `extra` carries learning state for this upload, e.g. the trend
    snapshot (tags/patterns used) under extra["trend"].
    """
    import datetime as dt
    path = os.path.join(base, REGISTRY)
    data = _load_json(path, {"topics": []})
    if not isinstance(data, dict):
        data = {"topics": []}
    entries = data.setdefault("topics", [])
    entry = {"topic": str(topic), "video_id": video_id, "kind": kind,
             "date": dt.datetime.now(dt.timezone.utc).isoformat()}
    if extra:
        entry.update(extra)
    entries.append(entry)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    return entries
