"""Content-shift engine: if a cluster is not earning views, move.

Pure decision logic + small JSON state. When the last 3-4 mature long
videos all perform very weakly, the next videos shift angle/cluster
toward high-CPM mystery-adjacent territory (money, business, tech,
aviation, maritime, history, science) instead of repeating the same
documentary formula. Cooldown + videos-since-shift stop thrashing;
clusters that actually performed are preferred when data exists.
Channel identity stays Case Unclosed: angles shift, brand does not.
"""
import datetime as dt
import json
import os

STATE = "content_shift.json"

CLUSTERS = (
    {"name": "money mystery", "niche": "money heist fraud mystery documentary",
     "guidance": "vanished fortunes, heists, frauds, insurance scams, "
                 "stolen treasure — money angle first, mystery second"},
    {"name": "business collapse",
     "niche": "business empire collapse documentary",
     "guidance": "companies/empires that collapsed mysteriously, "
                 "founders who vanished, boardroom secrets"},
    {"name": "tech / AI mystery", "niche": "tech internet AI mystery documentary",
     "guidance": "lost crypto, rogue software, unexplained signals, "
                 "internet disappearances, cipher/code cases"},
    {"name": "aviation mystery", "niche": "aviation disappearance documentary",
     "guidance": "missing flights, cockpit recordings, black-box cases"},
    {"name": "maritime mystery", "niche": "ship disappearance mystery documentary",
     "guidance": "ghost ships, lighthouse vanishings, sea cold cases"},
    {"name": "historical cold case", "niche": "historical cold case documentary",
     "guidance": "royal/war/expedition cases with documents and maps"},
    {"name": "science mystery", "niche": "unexplained science phenomenon documentary",
     "guidance": "experiments, space and physics cases with evidence"},
    {"name": "true-crime cold case", "niche": "unsolved cold case documentary",
     "guidance": "detective-led cold cases, evidence-first storytelling"},
)
DEFAULT_CLUSTER = "true-crime cold case"


def cluster_names():
    return [c["name"] for c in CLUSTERS]


def cluster_by_name(name):
    return next((c for c in CLUSTERS if c["name"] == name), CLUSTERS[-1])


def load_state(path=STATE):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {"cluster": DEFAULT_CLUSTER, "history": [],
            "videos_since_shift": 0, "last_shift": None}


def save_state(state, path=STATE):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1, ensure_ascii=False)
    except OSError:
        pass
    return state


def _views_per_day(video):
    if video.get("views_per_day") is not None:
        return float(video["views_per_day"])
    age = max(float(video.get("age_days") or 0), 0.25)
    return float(video.get("views") or 0) / age


def cluster_performance(videos):
    """{cluster: avg views/day} from videos tagged with a cluster."""
    totals, counts = {}, {}
    for video in videos or []:
        name = video.get("cluster")
        if name in cluster_names():
            totals[name] = totals.get(name, 0) + _views_per_day(video)
            counts[name] = counts.get(name, 0) + 1
    return {k: round(totals[k] / counts[k], 2) for k in totals}


def decide_shift(videos, state=None, now=None, env=None):
    """Pure: should the next video shift cluster, and to what?

    videos: newest-first or any order dicts with views/age_days (or
    views_per_day) and optional cluster. Only mature videos count.
    """
    env = os.environ if env is None else env
    state = state or load_state()
    now = now or dt.datetime.now(dt.timezone.utc)

    def _num(name, default):
        try:
            return float(env.get(name, default))
        except (TypeError, ValueError):
            return float(default)

    min_mature = int(_num("SHIFT_MIN_MATURE", 3))
    weak_below = _num("SHIFT_WEAK_VIEWS_PER_DAY", 5)
    cooldown_days = _num("SHIFT_COOLDOWN_DAYS", 3)
    min_videos = int(_num("SHIFT_MIN_VIDEOS", 4))
    current = state.get("cluster") or DEFAULT_CLUSTER
    mature = [v for v in videos or []
              if float(v.get("age_days") or 0) >= 2]
    mature.sort(key=lambda v: str(v.get("published_at") or ""), reverse=True)
    recent = mature[:4]
    base = {"shift": False, "from": current, "to": current,
            "recent_views_per_day": [round(_views_per_day(v), 2)
                                     for v in recent]}
    if str(env.get("CONTENT_SHIFT", "on")).lower() == "off":
        return {**base, "reason": "content shift disabled by env"}
    if len(recent) < min_mature:
        return {**base, "reason": f"only {len(recent)} mature videos, "
                                  "not enough data to shift"}
    if not all(_views_per_day(v) < weak_below for v in recent):
        return {**base, "reason": "recent videos not all weak; stay"}
    last = state.get("last_shift")
    if last:
        try:
            last_dt = dt.datetime.fromisoformat(
                str(last).replace("Z", "+00:00"))
            if (now - last_dt).days < cooldown_days:
                return {**base, "reason": "cooldown after last shift"}
        except ValueError:
            pass
    if int(state.get("videos_since_shift") or 0) < min_videos \
            and state.get("history"):
        return {**base, "reason": "not enough videos since last shift"}
    performance = cluster_performance(mature)
    tried = {h.get("to") for h in state.get("history", [])[-3:]}
    candidates = [c for c in CLUSTERS
                  if c["name"] != current and c["name"] not in tried]
    if not candidates:
        candidates = [c for c in CLUSTERS if c["name"] != current]
    # Prefer a cluster with proven performance; else highest-CPM order.
    proven = [c for c in candidates if c["name"] in performance]
    if proven:
        target = max(proven, key=lambda c: performance[c["name"]])
        why = f"proven cluster ({performance[target['name']]} views/day)"
    else:
        target = candidates[0]
        why = "next high-CPM cluster in rotation"
    return {**base, "shift": True, "to": target["name"],
            "reason": f"last {len(recent)} mature videos all under "
                      f"{weak_below} views/day; shifting to "
                      f"{target['name']} ({why})"}


def apply_shift(state, decision, now=None):
    """Record a shift decision into state (pure-ish, returns new state)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    state = dict(state or load_state())
    state.setdefault("history", [])
    if decision.get("shift"):
        state["history"] = (state["history"] + [{
            "from": decision.get("from"), "to": decision.get("to"),
            "reason": decision.get("reason"),
            "date": now.isoformat(),
            "recent_views_per_day": decision.get(
                "recent_views_per_day", []),
        }])[-20:]
        state["cluster"] = decision["to"]
        state["last_shift"] = now.isoformat()
        state["videos_since_shift"] = 0
    else:
        state["cluster"] = decision.get("to") or state.get(
            "cluster", DEFAULT_CLUSTER)
        state["videos_since_shift"] = int(
            state.get("videos_since_shift") or 0) + 1
    return state


def guidance(state=None, decision=None):
    """Prompt guidance for the active cluster."""
    state = state or load_state()
    name = (decision or {}).get("to") or state.get("cluster") \
        or DEFAULT_CLUSTER
    cluster = cluster_by_name(name)
    return (f"Content direction (views+earning focus): this video's "
            f"cluster is '{cluster['name']}' — {cluster['guidance']}. "
            "Stay inside the Case Unclosed mystery identity, target "
            "Tier-1 English viewers, and do not repeat a case already "
            "covered. If recent videos in another cluster earned views, "
            "borrow their packaging angle, never their exact topic.")
