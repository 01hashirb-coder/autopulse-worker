"""Growth / monetisation strategy: pure logic, no network, no promises.

Research basis (see STRATEGY.md for sources): finance/business/legal/tech
advertisers pay the highest CPMs and Tier-1 English audiences (US/UK/CA/AU)
earn several times more per view than lower-tier geographies, while
YouTube discovery rewards satisfied watch time (packaging CTR x retention).
Case Unclosed stays a mystery channel; this module steers topic choice
toward high-CPM angles *inside* that identity (money crimes, vanished
fortunes, business collapses, tech/aviation/maritime mysteries) instead
of random category hopping, which would break channel identity and hurt
the Partner Program review. Nothing here guarantees views or revenue.
"""
import datetime as dt
import json
import os
import re

# --- High-CPM mystery-adjacent angles -------------------------------------
# cpm/tier1/advertiser/evergreen/visual are 0..10 planning scores, not
# measured rates. YouTube publishes no per-niche CPM; see STRATEGY.md.
ANGLES = (
    {"name": "money crime / heist / fraud",
     "keywords": ("heist", "fraud", "scam", "ponzi", "stolen", "robbery",
                  "bank", "million", "billion", "fortune", "treasure",
                  "gold", "diamond", "ransom", "embezzle", "laundering"),
     "cpm": 10, "tier1": 9, "advertiser": 8, "evergreen": 9, "visual": 8},
    {"name": "business empire collapse",
     "keywords": ("company", "business", "empire", "bankrupt", "ceo",
                  "founder", "startup", "airline", "hotel", "casino",
                  "insurance", "lawsuit", "court", "legal"),
     "cpm": 9, "tier1": 9, "advertiser": 9, "evergreen": 8, "visual": 7},
    {"name": "tech / AI / internet mystery",
     "keywords": ("computer", "internet", "software", "ai", "crypto",
                  "bitcoin", "password", "hacker", "satellite", "signal",
                  "radio", "code", "cipher", "technology"),
     "cpm": 9, "tier1": 10, "advertiser": 9, "evergreen": 7, "visual": 7},
    {"name": "aviation mystery",
     "keywords": ("flight", "plane", "airplane", "pilot", "airport",
                  "cockpit", "aviation", "aircraft", "black box"),
     "cpm": 7, "tier1": 9, "advertiser": 8, "evergreen": 9, "visual": 9},
    {"name": "maritime / ship mystery",
     "keywords": ("ship", "boat", "sailor", "lighthouse", "ocean",
                  "island", "coast", "harbour", "harbor", "submarine"),
     "cpm": 6, "tier1": 8, "advertiser": 8, "evergreen": 9, "visual": 10},
    {"name": "historical cold case",
     "keywords": ("century", "war", "king", "queen", "royal", "ancient",
                  "expedition", "explorer", "expedition", "archive"),
     "cpm": 6, "tier1": 8, "advertiser": 9, "evergreen": 10, "visual": 8},
    {"name": "science / unexplained phenomenon",
     "keywords": ("scientist", "experiment", "laboratory", "space",
                  "astronaut", "physics", "signal", "phenomenon"),
     "cpm": 7, "tier1": 9, "advertiser": 9, "evergreen": 8, "visual": 8},
    {"name": "true-crime cold case",
     "keywords": ("murder", "killer", "detective", "police", "missing",
                  "disappeared", "vanished", "case", "evidence", "suspect"),
     "cpm": 5, "tier1": 8, "advertiser": 6, "evergreen": 9, "visual": 8},
    {"name": "property / place mystery",
     "keywords": ("house", "mansion", "hotel", "town", "village",
                  "property", "estate", "room", "building"),
     "cpm": 7, "tier1": 8, "advertiser": 8, "evergreen": 8, "visual": 9},
)

# Words that tend to reduce advertiser-friendliness when foregrounded.
AD_RISK_WORDS = ("gore", "brutal", "torture", "suicide", "corpse",
                 "mutilated", "graphic", "execution video", "child abuse")
TIER1_PLACES = ("america", "american", "usa", "new york", "california",
                "texas", "florida", "london", "britain", "british",
                "england", "scotland", "canada", "australia", "dollar")
NEWSY_WORDS = ("today", "breaking", "just happened", "this week", "viral")

DEFAULT_WEIGHTS = {"cpm": 0.30, "tier1": 0.20, "advertiser": 0.15,
                   "evergreen": 0.15, "visual": 0.10, "trend": 0.10}


def _weights(env=None):
    env = os.environ if env is None else env
    weights = dict(DEFAULT_WEIGHTS)
    for key in weights:
        raw = env.get(f"STRATEGY_WEIGHT_{key.upper()}")
        if raw:
            try:
                weights[key] = max(0.0, float(raw))
            except ValueError:
                pass
    total = sum(weights.values()) or 1.0
    return {k: v / total for k, v in weights.items()}


def _tokens(text):
    return set(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def match_angle(topic, title="", tags=()):
    """Best-matching high-CPM angle for a topic, or None."""
    haystack = f"{topic} {title} {' '.join(tags or [])}".lower()
    best, best_hits = None, 0
    for angle in ANGLES:
        hits = sum(1 for kw in angle["keywords"] if kw in haystack)
        if hits > best_hits:
            best, best_hits = angle, hits
    return best if best_hits else None


def score_topic(topic, title="", tags=(), trend_brief=None, env=None):
    """Score a topic 0..100 for views+earning potential. Pure.

    Components: cpm, tier1, advertiser, evergreen, visual, trend.
    Returns dict(total, angle, components, reasons).
    """
    text = f"{topic} {title}".lower()
    angle = match_angle(topic, title, tags)
    base = angle or {"name": "general mystery", "cpm": 4, "tier1": 6,
                     "advertiser": 7, "evergreen": 8, "visual": 7}
    comp = {k: float(base[k]) for k in
            ("cpm", "tier1", "advertiser", "evergreen", "visual")}
    reasons = [f"angle: {base['name']}"]
    if any(place in text for place in TIER1_PLACES):
        comp["tier1"] = min(10, comp["tier1"] + 1)
        reasons.append("Tier-1 place/audience hook")
    if "$" in str(title) or "million" in text or "billion" in text:
        comp["cpm"] = min(10, comp["cpm"] + 1)
        reasons.append("money amount in packaging")
    risks = [w for w in AD_RISK_WORDS if w in text]
    if risks:
        comp["advertiser"] = max(0, comp["advertiser"] - 3)
        reasons.append("advertiser-risk wording: " + ", ".join(risks))
    if any(w in text for w in NEWSY_WORDS):
        comp["evergreen"] = max(0, comp["evergreen"] - 3)
        reasons.append("newsy wording ages fast")
    # Trend fit: topic tokens appearing in underserved angles / clusters.
    comp["trend"] = 4.0
    brief = trend_brief or {}
    topic_tokens = _tokens(topic)
    for group in ("underserved", "clusters"):
        for row in brief.get(group, []) or []:
            keyword = str(row.get("keyword", "")).lower()
            if keyword and _tokens(keyword) & topic_tokens:
                comp["trend"] = 9.0 if group == "underserved" else 7.0
                reasons.append(f"trend fit: {group} '{keyword}'")
                break
    weights = _weights(env)
    total = sum(comp[k] * weights[k] for k in weights) * 10
    return {"total": round(total, 1), "angle": base["name"],
            "components": {k: round(v, 1) for k, v in comp.items()},
            "reasons": reasons}


def rank_topics(candidates, trend_brief=None, env=None):
    """candidates: iterable of topic strings or dicts(topic/title/tags)."""
    rows = []
    for cand in candidates or []:
        if isinstance(cand, dict):
            scored = score_topic(cand.get("topic", ""), cand.get("title", ""),
                                 cand.get("tags", ()), trend_brief, env)
            rows.append({**cand, "strategy": scored})
        else:
            rows.append({"topic": cand,
                         "strategy": score_topic(cand, trend_brief=trend_brief,
                                                 env=env)})
    return sorted(rows, key=lambda r: r["strategy"]["total"], reverse=True)


def angle_guidance():
    """Prompt guidance: steer Gemini to high-CPM mystery angles."""
    names = "; ".join(a["name"] for a in ANGLES[:6])
    return (
        "Audience strategy: English-speaking Tier-1 viewers (US/UK/CA/AU). "
        "Stay inside the Case Unclosed mystery identity, but prefer "
        f"high-value angles when the facts allow: {names}. Money, business, "
        "insurance/legal, tech and aviation angles attract stronger "
        "advertisers than generic horror. Never invent a money/business "
        "angle the case does not have, and keep wording advertiser-friendly "
        "(no graphic gore in title/thumbnail/first minute).")


def packaging_guidance():
    """Research-based packaging rules for prompts (see STRATEGY.md)."""
    return (
        "Packaging rules (discovery = click x satisfied watch): title and "
        "thumbnail are ONE unit seen in under a second; thumbnail text "
        "max 3 words and must not repeat the title; title 40-60 chars, "
        "curiosity gap with a truthful payoff, front-load the deciding "
        "words; the first 30 seconds must visibly deliver the title/"
        "thumbnail promise (same subject, same question) or retention "
        "collapses; description first two lines restate the primary search "
        "phrase and the payoff before links/chapters; tags only when "
        "relevant to this exact subject.")


def packaging_issues(pack):
    """Extra packaging checks beyond quality.score_package. Pure."""
    issues = []
    title = str(pack.get("title", ""))
    thumb_words = len(str(pack.get("thumb_text", "")).split())
    if thumb_words > 3:
        issues.append("thumbnail text over 3 words (mobile readability)")
    if 0 < len(title) < 40:
        issues.append("title under 40 chars (weak curiosity/search signal)")
    description = str(pack.get("description", "")).strip()
    if len(description.split()) < 40:
        issues.append("description too thin for search/suggested context")
    scenes = pack.get("scenes", [])
    if scenes and title:
        title_tokens = {t for t in _tokens(title) if len(t) > 3}
        hook_tokens = _tokens(scenes[0].get("narration", ""))
        if title_tokens and not (title_tokens & hook_tokens):
            issues.append("first scene does not echo title promise")
    return issues


# --- Monetisation tracker ---------------------------------------------------
# Full ad tier today; new-applicant bars double on 2027-02-01 (STRATEGY.md).
THRESHOLDS = {"subscribers": 1000, "watch_hours": 4000,
              "shorts_views_90d": 10_000_000}
THRESHOLDS_2027 = {"subscribers": 1000, "watch_hours": 8000,
                   "shorts_views_90d": 20_000_000}
DEADLINE_2027 = dt.date(2027, 1, 31)


def _pace(remaining, per_day):
    if remaining <= 0:
        return 0.0
    if not per_day or per_day <= 0:
        return None
    return round(remaining / per_day, 1)


def monetisation_progress(subscribers=None, watch_hours=None,
                          shorts_views_90d=None, subs_per_day=None,
                          watch_hours_per_day=None,
                          shorts_views_per_day=None, today=None):
    """Progress + pace projection. Unknown inputs stay None, never faked."""
    today = today or dt.date.today()
    out = {"today": today.isoformat(), "thresholds": dict(THRESHOLDS),
           "thresholds_2027": dict(THRESHOLDS_2027),
           "days_to_2027_deadline": max(0, (DEADLINE_2027 - today).days)}
    values = {"subscribers": subscribers, "watch_hours": watch_hours,
              "shorts_views_90d": shorts_views_90d}
    rates = {"subscribers": subs_per_day,
             "watch_hours": watch_hours_per_day,
             "shorts_views_90d": shorts_views_per_day}
    for key, goal in THRESHOLDS.items():
        value = values[key]
        entry = {"value": value, "goal": goal,
                 "pct": (round(100 * value / goal, 1)
                         if value is not None else None),
                 "remaining": (max(0, goal - value)
                               if value is not None else None),
                 "days_at_current_pace": (
                     _pace(max(0, goal - value), rates[key])
                     if value is not None else None),
                 "needed_per_day_by_deadline": None}
        if value is not None and out["days_to_2027_deadline"] > 0:
            entry["needed_per_day_by_deadline"] = round(
                max(0, goal - value) / out["days_to_2027_deadline"], 2)
        out[key] = entry
    subs_ok = (subscribers is not None
               and subscribers >= THRESHOLDS["subscribers"])
    hours_ok = (watch_hours is not None
                and watch_hours >= THRESHOLDS["watch_hours"])
    shorts_ok = (shorts_views_90d is not None
                 and shorts_views_90d >= THRESHOLDS["shorts_views_90d"])
    out["eligible_now"] = bool(subs_ok and (hours_ok or shorts_ok))
    # Binding constraint = slowest known pace among required legs.
    paces = [out["subscribers"]["days_at_current_pace"]]
    leg_paces = [p for p in (out["watch_hours"]["days_at_current_pace"],
                             out["shorts_views_90d"]["days_at_current_pace"])
                 if p is not None]
    if leg_paces:
        paces.append(min(leg_paces))
    known = [p for p in paces if p is not None]
    out["projected_days"] = max(known) if len(known) == len(paces) else None
    return out


def format_monetisation(progress):
    """Markdown lines for channel_report.md."""
    if not progress:
        return []
    lines = ["", "## Monetisation pace",
             f"- Full ad tier today: {THRESHOLDS['subscribers']:,} subs + "
             f"{THRESHOLDS['watch_hours']:,} watch hours (12 mo) or "
             f"{THRESHOLDS['shorts_views_90d']:,} Shorts views (90 d). "
             f"New-applicant bars double on 2027-02-01 "
             f"({progress.get('days_to_2027_deadline')} days left)."]
    labels = {"subscribers": "Subscribers", "watch_hours": "Watch hours",
              "shorts_views_90d": "Shorts views (90 d)"}
    for key, label in labels.items():
        entry = progress.get(key, {})
        if entry.get("value") is None:
            lines.append(f"- {label}: unknown (analytics/channel data "
                         "not available this run)")
            continue
        pace = entry.get("days_at_current_pace")
        pace_text = (f", ~{pace:.0f} days at current pace"
                     if pace is not None else ", pace unknown")
        lines.append(f"- {label}: {entry['value']:,.0f} / "
                     f"{entry['goal']:,} ({entry['pct']}%){pace_text}; "
                     f"needs {entry['needed_per_day_by_deadline']}/day "
                     "by 2027-01-31")
    lines.append("- Note: watch-hours/subs pace are estimates from recent "
                 "analytics; YouTube Studio > Earn is the source of truth "
                 "for qualified totals.")
    if progress.get("eligible_now"):
        lines.append("- Thresholds met on known data: apply in YouTube "
                     "Studio > Earn (review still applies).")
    elif progress.get("projected_days") is not None:
        lines.append(f"- Projected eligibility in "
                     f"~{progress['projected_days']:.0f} days at current "
                     "pace (projection, not a guarantee).")
    return lines


# --- Free-tier budget guard -------------------------------------------------
LEDGER = "budget_ledger.json"
DEFAULT_CAPS = {"gemini_calls": 60, "youtube_units": 8000,
                "pixabay_calls": 3000}


def budget_caps(env=None):
    env = os.environ if env is None else env
    caps = dict(DEFAULT_CAPS)
    for key in caps:
        raw = env.get(f"BUDGET_{key.upper()}_DAY")
        if raw:
            try:
                caps[key] = max(1, int(raw))
            except ValueError:
                pass
    return caps


def load_ledger(path=LEDGER, today=None):
    today = (today or dt.date.today()).isoformat()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("date") == today:
            return {"date": today,
                    **{k: int(data.get(k, 0)) for k in DEFAULT_CAPS}}
    except (OSError, ValueError, AttributeError):
        pass
    return {"date": today, **{k: 0 for k in DEFAULT_CAPS}}


def record_usage(kind, amount=1, path=LEDGER, today=None):
    """Best-effort ledger update; never raises, returns the ledger."""
    ledger = load_ledger(path, today)
    if kind in DEFAULT_CAPS:
        ledger[kind] = ledger.get(kind, 0) + int(amount)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(ledger, f, indent=1)
    except OSError:
        pass
    return ledger


def budget_plan(ledger=None, env=None, script_passes=3, clips_per_long=3):
    """Graceful degradation plan from today's usage vs soft caps. Pure."""
    ledger = ledger or load_ledger()
    caps = budget_caps(env)
    ratios = {k: ledger.get(k, 0) / caps[k] for k in caps}
    worst = max(ratios.values()) if ratios else 0
    if worst >= 1.0:
        mode, passes, clips = "critical", 1, 1
    elif worst >= 0.75:
        mode, passes, clips = "tight", min(script_passes, 2), min(clips_per_long, 2)
    else:
        mode, passes, clips = "normal", script_passes, clips_per_long
    return {"mode": mode, "script_passes": max(1, passes),
            "clips_per_long": max(0, clips),
            "usage": {k: ledger.get(k, 0) for k in caps}, "caps": caps,
            "ratios": {k: round(v, 2) for k, v in ratios.items()}}
