"""Seekhne wala hissa: har run par data jama karta hai aur agli video ka style chunta hai."""
import datetime as dt, json, os, random, re
from googleapiclient.discovery import build

import strategy

import analytics

BRAIN = "brain.json"
CHANNEL = "@caseunclosed07"  # yahan apna YouTube handle likhein, maslan "@MyChannel"
STYLES = {
    "title": ["a direct question", "'The ... That Nobody Can Explain' form", "subject name, colon, shocking detail",
              "a specific number or date plus the mystery"],
    "hook": ["open on the final known moment", "open on the strangest piece of evidence",
             "open with a question to the viewer", "open inside a vivid scene, present tense"],
    "thumb": ["close-up of a frightened human face", "one lone object in a vast dark landscape",
              "weathered old photograph look", "dramatic night scene with one strong light source"],
}


def load():
    try:
        with open(BRAIN, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"videos": {}, "market": {}}


def save(data):
    with open(BRAIN, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def now():
    return dt.datetime.now(dt.timezone.utc)


def per_day(video):
    born = dt.datetime.fromisoformat(video["snippet"]["publishedAt"].replace("Z", "+00:00"))
    age = max((now() - born).total_seconds() / 86400, 0.25)
    stats = video.get("statistics", {})
    views, likes = int(stats.get("viewCount", 0)), int(stats.get("likeCount", 0))
    return round((views + 20 * likes) / age, 2), age, views, likes


def details(yt, ids):
    return yt.videos().list(part="snippet,statistics", id=",".join(ids)).execute()["items"] if ids else []


def find_channel(yt):
    """CHANNEL se, warna kisi bhi apni public video se."""
    if CHANNEL:
        key = "id" if CHANNEL.startswith("UC") else "forHandle"
        items = yt.channels().list(part="contentDetails", **{key: CHANNEL}).execute().get("items")
        if items:
            return items[0]
        print(f"[WARN] Channel nahi mila: {CHANNEL}")
    known = [os.environ.get("SEED_VIDEO", "RZbtEqOhJHE")] + list(load()["videos"])[-40:]
    for video in details(yt, known):
        items = yt.channels().list(part="contentDetails", id=video["snippet"]["channelId"]).execute().get("items")
        if items:
            return items[0]
    return None


def channel_video_ids(yt):
    """Channel ki aakhri 50 public uploads (purani bhi)."""
    channel = find_channel(yt)
    if not channel:
        print("[WARN] brain.py mein CHANNEL = \"@aapkahandle\" likhein")
        return []
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50).execute()
    return [i["contentDetails"]["videoId"] for i in items["items"]]


def revised():
    """Jin videos ka title/thumbnail audit ne badla, unka style score ab saaf nahi."""
    try:
        with open("audit.json", encoding="utf-8") as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def check_own(yt, data):
    """Apni purani videos ka analysis."""
    for v in details(yt, channel_video_ids(yt)):
        if "#Shorts" not in v["snippet"]["title"]:
            data["videos"].setdefault(v["id"], {})
    ids = list(data["videos"])[-50:]
    signals = analytics.fetch_video_signals(ids)  # scope na ho to {}
    for v in details(yt, ids):
        score, age, views, likes = per_day(v)
        row = data["videos"][v["id"]]
        row.update(score=score, age=round(age, 1), views=views, likes=likes,
                   title=v["snippet"]["title"])
        if v["id"] in signals:  # retention/watch-time views se zyada sach hai
            row["analytics"] = signals[v["id"]]
            row["score"] = round(score + signals[v["id"]].get(
                "signal_score", 0) / 10, 2)


def study_market(yt, niche, data):
    """Niche ki kamyab videos ka dataset, waqt ke saath barhta hai."""
    since = (now() - dt.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = yt.search().list(part="id", q=niche, type="video", order="viewCount", publishedAfter=since,
                             videoDuration="medium", relevanceLanguage="en", maxResults=25).execute()
    for v in details(yt, [i["id"]["videoId"] for i in found["items"]]):
        score, _, views, likes = per_day(v)
        data["market"][v["id"]] = {"title": v["snippet"]["title"], "score": score, "views": views,
                                   "likes": likes, "tags": v["snippet"].get("tags", [])[:8]}
    best = sorted(data["market"].items(), key=lambda x: x[1]["score"], reverse=True)[:200]
    data["market"] = dict(best)


def choose(data, kind):
    """Pehle har style azmao, phir 75% behtareen, 25% naya tajurba."""
    scores = {s: [] for s in STYLES[kind]}
    used = {s: 0 for s in STYLES[kind]}
    skip = revised()
    for video_id, v in data["videos"].items():
        if video_id in skip:
            continue
        style = v.get("plan", {}).get(kind)
        if style in scores:
            used[style] += 1
            if v.get("age", 0) >= 2:
                scores[style].append(v["score"])
    fewest = min(used.values())
    if fewest < 3 or random.random() < 0.25:
        return random.choice([s for s in used if used[s] == fewest])
    # thore data par andha bharosa na ho, is liye +3 (shrinkage)
    return max(scores, key=lambda s: sum(scores[s]) / (len(scores[s]) + 3))


def study(niche):
    data = load()
    try:
        yt = build("youtube", "v3", developerKey=os.environ["YOUTUBE_API_KEY"])
        check_own(yt, data)
        study_market(yt, niche, data)
    except Exception as e:
        print(f"[WARN] Analysis skipped: {type(e).__name__}")
    save(data)
    plan = {kind: choose(data, kind) for kind in STYLES}
    market = sorted(data["market"].values(), key=lambda v: v["score"], reverse=True)[:12]
    mature = sorted((v for v in data["videos"].values() if v.get("age", 0) >= 2),
                    key=lambda v: v["score"], reverse=True)
    text = strategy.angle_guidance() + "\n"
    text += (f"Use this title style: {plan['title']}. Hook style: {plan['hook']}. Thumbnail style: {plan['thumb']}.\n"
            f"Proven videos in this niche (learn the appeal, never copy): "
            f"{[(v['title'], v['views'], v['tags']) for v in market]}\n")
    if len(mature) >= 6:
        text += (f"Our best videos: {[v['title'] for v in mature[:5]]}. "
                 f"Our weakest: {[v['title'] for v in mature[-5:]]}. Build on what works.\n")
    print(f"   brain: {len(data['videos'])} own, {len(data['market'])} market videos | {plan}")
    return text, plan


def record(video_id, topic, plan):
    data = load()
    data["videos"][video_id] = {"topic": topic, "plan": plan}
    save(data)
