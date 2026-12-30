"""Har 2 ghante: channel ka audit, aur kamzor videos ka title / tags / thumbnail behtar karna."""
import datetime as dt, json, os, time
import requests
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
import brain, worker

LOG, REPORT = "audit.json", "audit_report.md"
MIN_AGE_DAYS = 3      # is se pehle data hi nahi hota
LOW_VIEWS = 50        # is se kam views = kamzor
WAIT_DAYS = 7         # tabdeeli ka asar dekhne ka waqt
MAX_CHANGES = 2       # ek video par zindagi mein
PER_RUN = 2
SCOPE = "https://www.googleapis.com/auth/youtube"


def load_log():
    try:
        with open(LOG, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def owner_client():
    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"])
    from google.auth.transport.requests import Request
    creds.refresh(Request())
    info = requests.get("https://oauth2.googleapis.com/tokeninfo",
                        params={"access_token": creds.token}, timeout=30).json()
    scopes = info.get("scope", "").split()
    can_edit = SCOPE in scopes or SCOPE + ".force-ssl" in scopes
    return build("youtube", "v3", credentials=creds), can_edit


def competitors(public, subject):
    try:
        found = public.search().list(part="id", q=subject, type="video", maxResults=10).execute()
        items = brain.details(public, [i["id"]["videoId"] for i in found["items"]])
        return [(v["snippet"]["title"], v["statistics"].get("viewCount"), v["snippet"].get("tags", [])[:8])
                for v in items]
    except Exception as e:
        print(f"[WARN] Competitor search: {type(e).__name__}")
        return []


def ask_gemini(prompt):
    for model in worker.gemini_models():
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": worker.GEMINI_KEY}, timeout=180,
                              json={"contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"responseMimeType": "application/json"}})
            r.raise_for_status()
            out = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            out = out[0] if isinstance(out, list) else out
            if all(out.get(k) for k in ("title", "tags", "intro", "thumb_text", "thumb_prompt", "thumb_keyword")):
                return out
        except Exception as e:
            print(f"[WARN] {model}: {type(e).__name__}")
            time.sleep(10)
    return None


def improve(yt, public, video, can_edit):
    sn = video["snippet"]
    plan = ask_gemini(f"""This YouTube documentary gets very few views. Repackage it truthfully.
Current title: {sn['title']}
Description: {sn.get('description', '')[:800]}
Tags: {sn.get('tags', [])}
Videos ranking for this subject (title, views, tags): {competitors(public, sn['title'])}
Suggestions people type: {worker.search_suggestions()}
Return JSON: title (max 60 chars, search phrase first, curiosity, no false claims, not copied),
tags (15 strings), intro (2 sentences that start the description), thumb_text (2-4 words),
thumb_prompt (one clear subject on the right, no text), thumb_keyword (1-2 words).""")
    if not plan:
        return []
    done = []
    clean = lambda t: t.replace("<", "").replace(">", "")
    if can_edit:
        tags, size = [], 0
        for t in plan["tags"]:
            t = clean(t).strip()
            if t and size + len(t) + 3 <= 450:
                tags.append(t)
                size += len(t) + 3
        rest = sn.get("description", "").split("\n\n", 1)
        description = clean(plan["intro"]) + ("\n\n" + rest[1] if len(rest) > 1 else "")
        snippet = {"title": clean(plan["title"])[:100], "description": description[:4900],
                   "tags": tags, "categoryId": sn["categoryId"]}
        for key in ("defaultLanguage", "defaultAudioLanguage"):
            if sn.get(key):
                snippet[key] = sn[key]
        try:
            yt.videos().update(part="snippet", body={"id": video["id"], "snippet": snippet}).execute()
            done.append(f"title: {sn['title']} -> {snippet['title']} (tags, description bhi)")
        except Exception as e:
            print(f"[WARN] Update failed: {e}")
    try:
        os.makedirs("work", exist_ok=True)
        for old in ("work/bg.jpg", "work/video.mp4"):
            if os.path.exists(old):
                os.remove(old)
        worker.thumbnail(plan["thumb_text"], plan["thumb_prompt"], plan["thumb_keyword"])
        yt.thumbnails().set(videoId=video["id"], media_body=MediaFileUpload("thumbnail.jpg")).execute()
        done.append("naya thumbnail: " + plan["thumb_text"])
    except Exception as e:
        print(f"[WARN] Thumbnail update failed: {type(e).__name__}")
    return done


def main():
    public = build("youtube", "v3", developerKey=os.environ["YOUTUBE_API_KEY"])
    videos = brain.details(public, brain.channel_video_ids(public))
    log, today = load_log(), brain.now()
    rows, weak = [], []
    for v in videos:
        _, age, views, likes = brain.per_day(v)
        rows.append((views, likes, age, v["snippet"]["title"], v["id"]))
        changes = log.get(v["id"], [])
        rested = not changes or (today - dt.datetime.fromisoformat(changes[-1]["date"])).days >= WAIT_DAYS
        if ("#Shorts" not in v["snippet"]["title"] and age >= MIN_AGE_DAYS and views < LOW_VIEWS
                and len(changes) < MAX_CHANGES and rested):
            weak.append((len(changes), views, v))
    weak.sort(key=lambda x: x[:2])

    note = ""
    if weak:
        yt, can_edit = owner_client()
        if not can_edit:
            note = ("**Title/tags nahi badal sakte:** token ko `https://www.googleapis.com/auth/youtube` "
                    "scope chahiye. Abhi sirf thumbnail koshish hogi.")
        for _, views, v in weak[:PER_RUN]:
            done = improve(yt, public, v, can_edit)
            if done:
                log.setdefault(v["id"], []).append(
                    {"date": today.isoformat(), "views_before": views, "changes": done})
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=1, ensure_ascii=False)

    lines = ["# Channel audit", "", note, "", "| Views | Likes | Din | Video |", "|---|---|---|---|"]
    lines += [f"| {r[0]} | {r[1]} | {r[2]:.0f} | [{r[3].replace('|', '-')}](https://youtu.be/{r[4]}) |"
              for r in sorted(rows, reverse=True)]
    lines += ["", "## Tabdeeliyan"]
    for video_id, changes in log.items():
        for c in changes:
            lines.append(f"- {c['date'][:10]} `{video_id}` (views pehle {c['views_before']}): "
                         + "; ".join(c["changes"]))
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Audit: {len(rows)} videos, {len(weak)} kamzor. {note}")


if __name__ == "__main__":
    main()
