"""Channel-manager layer: daily report + health checks.

Pure stdlib. The auditor writes channel_report.md every run so the
owner (or a future frontend) can see the channel state at a glance:
what published, how it performs, which experiments are running, what
angles are queued next, and whether anything is unhealthy.
No external notifications are sent from here.
"""
import datetime as dt
import json
import os

import registry
import strategy

REQUIRED_SECRETS = (
    "YOUTUBE_API_KEY", "GEMINI_API_KEY", "PIXABAY_API_KEY",
    "YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN",
)

STATE_FILES = (
    "registry.json", "brain.json", "audit.json", "shorts.json",
    "used_topics.json", "trend_cache.json", "pinned_comments.json",
    "budget_ledger.json", "content_shift.json",
)

WORKFLOWS = (
    ".github/workflows/autopilot.yml",
    ".github/workflows/shorts.yml",
    ".github/workflows/audit.yml",
)


def _parse_date(value):
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def health_checks(env=None, base="."):
    """[{level: ok|warn|error, check, detail}] — names only, never values."""
    env = os.environ if env is None else env
    checks = []
    missing = [name for name in REQUIRED_SECRETS if not env.get(name)]
    checks.append({
        "level": "error" if missing else "ok",
        "check": "secrets",
        "detail": ("missing: " + ", ".join(missing)) if missing
                  else "all required secrets present",
    })
    for name in STATE_FILES:
        path = os.path.join(base, name)
        if not os.path.exists(path):
            checks.append({"level": "ok", "check": f"state:{name}",
                           "detail": "not created yet"})
            continue
        try:
            with open(path, encoding="utf-8") as f:
                json.load(f)
            checks.append({"level": "ok", "check": f"state:{name}",
                           "detail": "valid JSON"})
        except (OSError, json.JSONDecodeError) as e:
            checks.append({"level": "error", "check": f"state:{name}",
                           "detail": f"invalid JSON ({type(e).__name__})"})
    for name in WORKFLOWS:
        exists = os.path.exists(os.path.join(base, name))
        checks.append({"level": "ok" if exists else "warn",
                       "check": f"workflow:{os.path.basename(name)}",
                       "detail": "present" if exists else "missing"})
    topics = registry.load_topics(base)
    dupes = []
    for i, topic in enumerate(topics):
        other = registry.find_duplicate(topic, topics[:i], threshold=0.9)
        if other:
            dupes.append(f"{topic} ~ {other}")
    checks.append({
        "level": "warn" if dupes else "ok",
        "check": "duplicate-topics",
        "detail": "; ".join(dupes[:5]) if dupes
                  else f"{len(topics)} topics, no duplicates",
    })
    return checks


def log_health(checks):
    for row in checks or []:
        print(f"[HEALTH] {row['level'].upper()} {row['check']}: "
              f"{row['detail']}")
    bad = [c for c in checks or [] if c["level"] == "error"]
    print(f"[HEALTH] {len(checks or [])} checks, {len(bad)} errors")
    return bad


def _video_row(video):
    sn = video.get("snippet") or {}
    stats = video.get("statistics") or {}
    return {
        "id": video.get("id", ""),
        "title": sn.get("title", video.get("title", "")),
        "published_at": sn.get("publishedAt", video.get("published_at", "")),
        "views": int(stats.get("viewCount", video.get("views", 0)) or 0),
        "likes": int(stats.get("likeCount", video.get("likes", 0)) or 0),
    }


def daily_report(videos=(), signals=None, experiment_log=None,
                 trend_brief=None, health=None, errors=(), now=None,
                 monetisation=None, budget=None, recheck=None):
    """Pure: build the channel_report.md markdown."""
    now = now or dt.datetime.now(dt.timezone.utc)
    signals = signals or {}
    rows = [_video_row(v) for v in videos or []]
    today = [r for r in rows
             if (_parse_date(r["published_at"]) or now).date() == now.date()]
    week = [r for r in rows if _parse_date(r["published_at"])
            and (now - _parse_date(r["published_at"])).days < 7]
    total_views = sum(r["views"] for r in rows)
    retentions = [float(s["averageViewPercentage"]) for s in signals.values()
                  if s.get("averageViewPercentage") is not None]
    watch = sum(float(s.get("estimatedMinutesWatched") or 0)
                for s in signals.values())

    lines = [f"# Channel report — {now.date().isoformat()}", "",
             "## Today",
             f"- Long videos tracked: {len(rows)} "
             f"({len(today)} published today, {len(week)} in last 7 days)",
             f"- Total views (tracked long videos): {total_views}"]
    if retentions:
        lines.append(f"- Average retention: "
                     f"{sum(retentions) / len(retentions):.1f}% "
                     f"({len(retentions)} videos with analytics)")
        lines.append(f"- Watch time: {watch:.0f} minutes")
    else:
        lines.append("- Retention/watch time: analytics scope not "
                     "available yet (public views only)")

    lines += ["", "## Top videos"]
    top = sorted(rows, key=lambda r: r["views"], reverse=True)[:5]
    if top:
        for r in top:
            sig = signals.get(r["id"], {})
            extra = (f", retention {sig['averageViewPercentage']}%"
                     if sig.get("averageViewPercentage") is not None else "")
            lines.append(f"- {r['views']} views{extra} — "
                         f"[{r['title'].replace('|', '-')}](https://youtu.be/{r['id']})")
    else:
        lines.append("- No videos tracked yet.")

    lines += strategy.format_monetisation(monetisation)
    if budget:
        lines += ["", "## Free-tier budget today",
                  f"- Mode: {budget.get('mode')} "
                  f"(script passes {budget.get('script_passes')}, "
                  f"clips/long {budget.get('clips_per_long')})",
                  f"- Usage (estimates): {budget.get('usage')} "
                  f"of soft caps {budget.get('caps')}"]
    if recheck:
        lines += ["", "## 30-minute recheck (all videos)",
                  f"- {recheck.get('total', 0)} videos "
                  f"({recheck.get('long', 0)} long, "
                  f"{recheck.get('shorts', 0)} shorts); "
                  f"{recheck.get('weak_mature', 0)} weak mature; "
                  f"avg {recheck.get('avg_views_per_day', 0)} views/day",
                  "- Packaging experiments are data-gated, one variable "
                  "at a time. Videos are never deleted/re-uploaded to "
                  "chase response (reused/spam policy risk)."]
        proxies = [r.get("impression_proxy") for r in recheck.get("rows", [])
                   if r.get("impression_proxy") is not None]
        if proxies:
            lines.append(
                f"- Impression proxy (packaging/demand estimate, not "
                f"real impressions): avg "
                f"{sum(proxies) / len(proxies):.0f}/100 across "
                f"{len(proxies)} videos")
    lines += ["", "## Experiments running"]
    running = []
    for video_id, changes in (experiment_log or {}).items():
        for change in changes or []:
            when = _parse_date(change.get("date"))
            if when and (now - when).days < 7:
                running.append(f"- `{video_id}` "
                               f"{change.get('date', '')[:10]}: "
                               f"{'; '.join(change.get('changes', []))}")
    lines += running or ["- None in the last 7 days."]

    lines += ["", "## Next angles (trend brief)"]
    brief = trend_brief or {}
    if brief.get("underserved"):
        for angle in brief["underserved"]:
            lines.append(f"- Underserved: **{angle['keyword']}** "
                         f"(best {angle['best_views_per_day']:.0f} views/day, "
                         f"only {angle['videos']} recent videos)")
    if brief.get("clusters"):
        lines.append("- Active clusters: " + ", ".join(
            c["keyword"] for c in brief["clusters"][:6]))
    if not brief:
        lines.append("- No trend brief cached yet; next worker run "
                     "will fetch one.")

    lines += ["", "## Health"]
    for row in health or []:
        lines.append(f"- {row['level'].upper()} {row['check']}: "
                     f"{row['detail']}")
    if not health:
        lines.append("- Not checked this run.")
    if errors:
        lines += ["", "## API / quota errors this run"]
        lines += [f"- {e}" for e in errors]
    lines.append("")
    return "\n".join(lines)


def write_report(path="channel_report.md", **kwargs):
    text = daily_report(**kwargs)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return text
