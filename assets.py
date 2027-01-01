"""Copyright-safety: asset/license manifest (pure stdlib, testable).

Only known-safe sources are allowed into a video:
- Pixabay stock (Pixabay Content License)
- Wikimedia Commons public domain / CC0 only (unknown licence = rejected)
- Procedural/generated music and AI thumbnail (synthetic, disclosed)
- Owner-supplied licensed music files in assets/music/ (owner's licence)
Every asset used is recorded to work/assets.json for audit/monetisation.
"""
import json
import os

ALLOWED_LICENCES = (
    "pixabay content license",
    "public domain",
    "cc0",
    "procedural",
    "ai-generated",
    "owner-licensed",
)


def is_allowed_licence(licence):
    text = str(licence or "").strip().lower()
    if not text:
        return False
    return any(text.startswith(a) or a in text for a in ALLOWED_LICENCES)


def new_manifest(topic=""):
    return {"topic": str(topic or ""), "assets": []}


def add_asset(manifest, kind, source, licence, identifier="", url="", **extra):
    """Record one asset. Returns True if licence is allowed, else False
    (asset is still recorded, flagged, so an audit can see it)."""
    if not identifier:
        identifier = extra.get("id", "")
    allowed = is_allowed_licence(licence)
    manifest.setdefault("assets", []).append({
        "kind": str(kind), "source": str(source),
        "licence": str(licence or "unknown"),
        "id": str(identifier or ""), "url": str(url or ""),
        "allowed": allowed,
    })
    return allowed


def manifest_ok(manifest):
    return all(a.get("allowed") for a in manifest.get("assets", []))


def save_manifest(manifest, path="work/assets.json"):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)
    return path


def credits_summary(manifest):
    """Short human-readable credits block for the description."""
    counts = {}
    for asset in manifest.get("assets", []):
        if not asset.get("allowed"):
            continue
        key = (asset["source"], asset["licence"])
        counts[key] = counts.get(key, 0) + 1
    if not counts:
        return ""
    lines = ["Credits / licences:"]
    for (source, licence), n in sorted(counts.items()):
        lines.append(f"- {source} ({licence}) x{n}")
    lines.append("Narration and thumbnail are AI-generated and disclosed "
                 "as synthetic media.")
    return "\n".join(lines)
