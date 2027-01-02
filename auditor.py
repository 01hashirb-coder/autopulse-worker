"""Har 30 minute: channel ki SAARI videos recheck (health, views pace,
packaging). SEO/title/thumbnail tajurba sirf data-gated, ek waqt mein
ek cheez. Delete/re-upload/republish kabhi nahi: reused/spam policy
risk hai, response packaging experiments se badhaya jata hai."""
import datetime as dt, json, os, re, statistics, time
import requests
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
import analytics, brain, comments, manager, quality, strategy, trends, uploads, viral, worker

LOG, REPORT = "audit.json", "audit_report.md"
MIN_AGE_DAYS = 2      # is se pehle data kam hota hai
MIN_VIEWS = int(os.environ.get("AUDIT_MIN_VIEWS", "10"))  # experiment ke liye data
WAIT_DAYS = 7         # tabdeeli ka asar dekhne ka waqt
MAX_CHANGES = 3       # ek video par zindagi mein
PER_DAY = 3           # channel par roz zyada se zyada tajurbe
FIXES_PER_RUN = 4     # quota bachane ke liye
PLAYLIST = "Unsolved Mysteries - Full Documentaries"
MARK = "Watch next:"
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


def seconds(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    d, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return d * 86400 + h * 3600 + mi * 60 + s


def long_videos(public):
    """Channel ki SAARI public long videos (sirf aakhri 50 nahi)."""
    channel = brain.find_channel(public)
    if not channel:
        return []
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], None
    while True:
        res = public.playlistItems().list(part="contentDetails", playlistId=playlist,
                                          maxResults=50, pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in res["items"]]
        page = res.get("nextPageToken")
        if not page:
            break
    videos = []
    for i in range(0, len(ids), 50):
        videos += public.videos().list(part="snippet,statistics,contentDetails,status",
                                       id=",".join(ids[i:i + 50])).execute()["items"]
    return [v for v in videos if seconds(v["contentDetails"].get("duration")) > 180
            and v["status"]["privacyStatus"] == "public"]

def all_videos(public):
    """Channel ki SAARI public videos (long + Shorts), recheck ke liye."""
    channel = brain.find_channel(public)
    if not channel:
        return []
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], None
    while True:
        res = public.playlistItems().list(
            part="contentDetails", playlistId=playlist,
            maxResults=50, pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in res["items"]]
        page = res.get("nextPageToken")
        if not page:
            break
    videos = []
    for i in range(0, len(ids), 50):
        videos += public.videos().list(
            part="snippet,statistics,contentDetails,status",
            id=",".join(ids[i:i + 50])).execute()["items"]
    return [v for v in videos
            if v["status"]["privacyStatus"] == "public"]


def is_short(video):
    return seconds(video["contentDetails"].get("duration")) <= 180


def recheck_summary(videos):
    """30-min recheck ka khulasa: pace + packaging kamzoriyan. Pure-ish."""
    rows = []
    for v in videos or []:
        score, age, views, _likes = brain.per_day(v)
        rows.append({"id": v["id"], "title": v["snippet"]["title"],
                     "views": views, "age_days": round(age, 1),
                     "views_per_day": round(views / max(age, 0.25), 2),
                     "short": is_short(v),
                     "impression_proxy": viral.impression_proxy({
                         "title": v["snippet"]["title"],
                         "topic": v["snippet"]["title"],
                         "thumb_text": ""})["score"]})
    weak = [r for r in rows if r["age_days"] >= 2
            and r["views_per_day"] < 5]
    return {"total": len(rows),
            "long": sum(1 for r in rows if not r["short"]),
            "shorts": sum(1 for r in rows if r["short"]),
            "weak_mature": len(weak),
            "avg_views_per_day": round(
                sum(r["views_per_day"] for r in rows) / len(rows), 2)
            if rows else 0,
            "rows": rows}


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


def trend_brief(public):
    niche = os.environ.get("NICHE_QUERY", "unsolved mysteries documentary")
    return trends.get_trend_brief(
        niche,
        fetch_fn=lambda n: trends.fetch_trending_videos(public, n))


def package(public, sn, history):
    brief = trends.format_brief(trend_brief(public))
    return ask_gemini(f"""This YouTube documentary gets few views. Repackage it truthfully.
{brief}
Use only tags relevant to this exact subject; never stuff unrelated trending tags.
Current title: {sn['title']}
Description: {sn.get('description', '')[:800]}
Tags: {sn.get('tags', [])}
Earlier changes that did not work well enough, try a clearly different angle: {history}
Videos ranking for this subject (title, views, tags): {competitors(public, sn['title'])}
Suggestions people type: {worker.search_suggestions()}
Return JSON: title (max 60 chars, search phrase first, curiosity, no false claims, not copied),
tags (15 strings), intro (2 sentences that start the description), thumb_text (2-4 words),
thumb_prompt (one clear subject on the right, no text), thumb_keyword (1-2 words).""")


def clean(text):
    return text.replace("<", "").replace(">", "")


def tag_list(raw, public=None, topic="", title=""):
    """Gemini tags + relevant trend tags, limits enforced."""
    trend_tags = []
    if public is not None:
        trend_tags = trend_brief(public).get("top_tags", [])
    niche = os.environ.get("NICHE_QUERY", "unsolved mysteries documentary")
    return trends.recommend_tags(raw, trend_tags, topic=topic,
                                 title=title, niche=niche)


def update(yt, video, **changes):
    sn = video["snippet"]
    keep = ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage")
    body = {k: sn[k] for k in keep if sn.get(k)}
    body.update(changes)
    yt.videos().update(part="snippet", body={"id": video["id"], "snippet": body}).execute()
    sn.update(changes)


def fit_description(text, block):
    return text[:4900 - len(block)].rstrip() + block


def playlist_members(yt):
    """Playlist dhoondo ya banao; (id, jo videos pehle se hain)."""
    mine, page, pid = None, None, None
    while not pid:
        mine = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=page).execute()
        pid = next((p["id"] for p in mine["items"] if p["snippet"]["title"] == PLAYLIST), None)
        page = mine.get("nextPageToken")
        if not page:
            break
    if not pid:
        pid = yt.playlists().insert(part="snippet,status", body={
            "snippet": {"title": PLAYLIST}, "status": {"privacyStatus": "public"}}).execute()["id"]
    have, page = set(), None
    while True:
        res = yt.playlistItems().list(part="contentDetails", playlistId=pid, maxResults=50,
                                      pageToken=page).execute()
        have |= {i["contentDetails"]["videoId"] for i in res["items"]}
        page = res.get("nextPageToken")
        if not page:
            return pid, have


def hygiene(yt, public, videos):
    """Saaf kami: missing tags, 'Watch next' links, playlist. Ek dafa theek, dobara nahi chhera jata."""
    done = []
    best = sorted(videos, key=lambda v: brain.per_day(v)[0], reverse=True)
    for v in videos:
        if len(done) >= FIXES_PER_RUN:
            return done
        changes, what = {}, []
        desc = v["snippet"].get("description", "")
        others = [o for o in best if o["id"] != v["id"]][:3]
        if MARK not in desc and len(others) == 3:
            block = f"\n\n{MARK}\n" + "\n".join(
                f"{o['snippet']['title']}: https://youtu.be/{o['id']}" for o in others)
            changes["description"] = fit_description(desc, block)
            what.append("watch-next links")
        if len(v["snippet"].get("tags", [])) < 5:
            plan = package(public, v["snippet"], [])
            if plan:
                changes["tags"] = tag_list(plan["tags"], public,
                                       title=v["snippet"]["title"])
                what.append("tags")
        if changes:
            try:
                update(yt, v, **changes)
                done.append(f"`{v['id']}`: {', '.join(what)}")
            except Exception as e:
                print(f"[WARN] Fix failed: {e}")
    try:
        pid, have = playlist_members(yt)
        for v in [v for v in videos if v["id"] not in have][:max(FIXES_PER_RUN - len(done), 0)]:
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": v["id"]}}}).execute()
            done.append(f"`{v['id']}`: playlist mein add")
    except Exception as e:
        print(f"[WARN] Playlist: {e}")
    return done


def experiment(yt, public, video, changes, can_edit):
    """Ek waqt mein ek cheez: thumbnail, phir title, phir thumbnail. Tabhi pata chalta hai kya chala."""
    sn, n = video["snippet"], len(changes)
    plan = package(public, sn, [c["changes"] for c in changes])
    if not plan:
        return []
    try:
        if n % 2 == 1:
            if not can_edit:
                return []
            old, parts = sn["title"], sn.get("description", "").split("\n\n", 1)
            desc = clean(plan["intro"]) + ("\n\n" + parts[1] if len(parts) > 1 else "")
            update(yt, video, title=quality.clean_title(plan["title"], 100), description=desc[:4900],
                   tags=tag_list(plan["tags"], public,
                                 title=plan["title"]))
            return [f"title: {old} -> {sn['title']}"]
        os.makedirs("work", exist_ok=True)
        for f in ("work/bg.jpg", "work/video.mp4"):
            if os.path.exists(f):
                os.remove(f)
        worker.thumbnail(plan["thumb_text"], plan["thumb_prompt"], plan["thumb_keyword"])
        yt.thumbnails().set(videoId=video["id"], media_body=MediaFileUpload("thumbnail.jpg")).execute()
        return ["naya thumbnail: " + plan["thumb_text"]]
    except Exception as e:
        print(f"[WARN] Experiment failed: {e}")
        return []


def pick_weak(videos, log, today):
    """Channel ke median se neeche wali videos, sab se kam tajurbe wali pehle."""
    mature = [v for v in videos if brain.per_day(v)[1] >= MIN_AGE_DAYS]
    if len(mature) < 4:
        return []
    median = statistics.median(brain.per_day(v)[0] for v in mature)
    used = sum(c["date"][:10] == today.date().isoformat() for cs in log.values() for c in cs)
    weak = []
    for v in mature:
        score, age, views, _likes = brain.per_day(v)
        changes = log.get(v["id"], [])
        since = ((today - dt.datetime.fromisoformat(
            changes[-1]["date"])).days if changes else None)
        decision = viral.experiment_decision(
            age, views, score, median, changes_count=len(changes),
            days_since_change=since)
        if decision["act"]:
            weak.append((len(changes), score, v["id"], v))
    weak.sort(key=lambda x: x[:3])
    return [x[3] for x in weak][:max(min(PER_DAY - used, 1), 0)]


def main():
    public = build("youtube", "v3", developerKey=os.environ["YOUTUBE_API_KEY"])
    videos = long_videos(public)
    try:
        recheck = recheck_summary(all_videos(public))
    except Exception as e:
        print(f"[WARN] Full recheck skipped: {type(e).__name__}")
        recheck = recheck_summary(videos)
    print(f"Recheck: {recheck['total']} videos "
          f"({recheck['long']} long, {recheck['shorts']} shorts), "
          f"{recheck['weak_mature']} weak mature, "
          f"avg {recheck['avg_views_per_day']} views/day")
    log, today = load_log(), brain.now()
    yt, can_edit = owner_client()
    fixes = hygiene(yt, public, videos) if can_edit else []
    weak = pick_weak(videos, log, today)
    for v in weak:
        _, age, views, _ = brain.per_day(v)
        done = experiment(yt, public, v, log.get(v["id"], []), can_edit)
        if done:
            log.setdefault(v["id"], []).append({"date": today.isoformat(), "views_before": views,
                                                "per_day_before": round(views / age, 2), "changes": done})
    replies, comment_status = [], {"status": "edit scope missing"}
    if can_edit:
        try:
            replies, comment_status = comments.auto_reply(
                yt, all_videos(public), log)
        except Exception as e:
            comment_status = {"status": f"error: {type(e).__name__}"}
            print(f"[WARN] Comment replies skipped: {type(e).__name__}: {e}")
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=1, ensure_ascii=False)

    note = "" if can_edit else "**Edit band hai:** token ko `" + SCOPE + "` scope chahiye."
    signals = analytics.fetch_video_signals([v["id"] for v in videos])
    lines = ["# Channel audit", "", note, "",
             "| Views | Likes | Din | Retention % | Watch min | Video |",
             "|---|---|---|---|---|---|"]
    for v in sorted(videos, key=lambda v: brain.per_day(v)[2], reverse=True):
        _, age, views, likes = brain.per_day(v)
        sig = signals.get(v["id"], {})
        retention = sig.get("averageViewPercentage", "-")
        watch = sig.get("estimatedMinutesWatched", "-")
        lines.append(f"| {views} | {likes} | {age:.0f} | {retention} | {watch} | "
                     f"[{v['snippet']['title'].replace('|', '-')}]"
                     f"(https://youtu.be/{v['id']}) |")
    last = uploads.last_status()
    if last:
        lines += ["", "## Aakhri upload status",
                  f"- {last.get('kind')} {last.get('status')}"
                  + (f" ({last.get('error_class')})" if last.get("error_class") else "")
                  + f" — {last.get('at', '')[:16]} UTC"]
        if last.get("next_step"):
            lines.append(f"- Next step: {last['next_step']}")
    lines += ["", "## 30-minute recheck (saari videos)",
              f"- Total {recheck['total']} ({recheck['long']} long, "
              f"{recheck['shorts']} shorts); weak mature "
              f"{recheck['weak_mature']}; avg "
              f"{recheck['avg_views_per_day']} views/day. "
              "Experiments data-gated hain; delete/re-upload kabhi nahi."]
    lines += ["", "## Views diagnosis"]
    if not signals:
        lines.append("- Retention/watch-time data nahi mil raha: token ko "
                     "yt-analytics.readonly scope chahiye. Is ke baghair "
                     "system seekh nahi sakta ke log kahan video chhorte hain.")
    lines.append(f"- Avg {recheck['avg_views_per_day']} views/day, "
                 f"{recheck['weak_mature']} weak mature videos. "
                 "Impressions ka asal masla packaging + topic demand hai: "
                 "saturated topics ab demand check se private honge, "
                 "weak titles par experiments data-gated chalenge.")
    lines += ["", "## Comment replies",
              f"- Status: {comment_status}"]
    if replies:
        for r in replies:
            lines.append(f"- Video: {r['video']}")
            lines.append(f"  Comment: {r['comment']}")
            lines.append(f"  Reply: {r['reply']}")
    lines += ["", "## Tajurbe"]
    for video_id, changes in log.items():
        if video_id.startswith("_"):
            continue
        for c in changes:
            lines.append(f"- {c['date'][:10]} `{video_id}` (views pehle {c['views_before']}): "
                         + "; ".join(c["changes"]))
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    health = manager.health_checks(os.environ)
    manager.log_health(health)
    errors = [] if can_edit else ["metadata edit scope missing on refresh token"]
    subs = None
    try:
        channel_id = videos[0]["snippet"]["channelId"] if videos else None
        if channel_id:
            stats = public.channels().list(
                part="statistics", id=channel_id).execute()
            subs = int(stats["items"][0]["statistics"]
                       .get("subscriberCount", 0))
    except Exception as e:
        print(f"[WARN] Subscriber count skipped: {type(e).__name__}")
    watch_minutes = sum(float(s.get("estimatedMinutesWatched") or 0)
                        for s in signals.values())
    subs_gained = sum(float(s.get("subscribersGained") or 0)
                      for s in signals.values())
    monetisation = strategy.monetisation_progress(
        subscribers=subs,
        watch_hours=(round(watch_minutes / 60, 1) if signals else None),
        subs_per_day=(round(subs_gained / 28, 2) if signals else None),
        watch_hours_per_day=(round(watch_minutes / 60 / 28, 2)
                             if signals else None),
        today=today.date())
    manager.write_report(
        "channel_report.md", videos=videos, signals=signals,
        monetisation=monetisation,
        budget=strategy.budget_plan(),
        experiment_log=log,
        trend_brief=trends.load_cache().get(
            trends._cache_key(os.environ.get(
                "NICHE_QUERY", "unsolved mysteries documentary")), {}),
        health=health, errors=errors, now=today, recheck=recheck)
    print("Channel report: channel_report.md")
    print(f"Audit: {len(videos)} long videos, fixes: {fixes}, tajurbe: {len(weak)}. {note}")
    uploads.cleanup_tracked({"audit.json", "audit_report.md"})


if __name__ == "__main__":
    main()
