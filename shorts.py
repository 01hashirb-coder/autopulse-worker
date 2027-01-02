"""Alag Shorts mode: trend dekho, naya Short banao, upload karo, 24h baad audit karo."""
import datetime as dt, json, os, random, statistics, time
import requests
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
import assets as asset_manifest
import fxmotion
import visuals
import mood, seo, shift, uploads, viral
import worker, fx, quality, registry, trends

STATE = "shorts.json"
NICHE = os.environ.get("NICHE_QUERY", "unsolved mysteries")
PRIVACY = "public"  # Muhammad: har Short hamesha public
TREND_BRIEF = {}


def now():
    return dt.datetime.now(dt.timezone.utc)


def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(data):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def clean(text):
    return text.replace("<", "").replace(">", "")


def short_title(text):
    return quality.shorts_title(text)


def owner():
    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"])
    return build("youtube", "v3", credentials=creds)


def trending_titles(yt):
    """Pichle 3 din ke Shorts, views per hour ke hisaab se."""
    try:
        since = (now() - dt.timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        res = yt.search().list(part="id", q=NICHE, type="video", videoDuration="short", order="viewCount",
                               publishedAfter=since, relevanceLanguage="en", maxResults=25).execute()
        ids = ",".join(i["id"]["videoId"] for i in res["items"])
        rows = []
        for v in yt.videos().list(part="snippet,statistics", id=ids).execute()["items"]:
            born = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            hours = max((now() - born).total_seconds() / 3600, 1)
            rows.append((round(int(v["statistics"].get("viewCount", 0)) / hours), v["snippet"]["title"]))
        return sorted(rows, reverse=True)[:10]
    except Exception as e:
        print(f"[WARN] Trends failed: {type(e).__name__}")
        return []


def trend_brief(public):
    """Cached niche trend brief; {} par purana raw-trends tareeqa."""
    global TREND_BRIEF
    if not TREND_BRIEF:
        TREND_BRIEF = trends.get_trend_brief(
            NICHE,
            fetch_fn=lambda niche: trends.fetch_trending_videos(
                public, niche, days=7))
    return TREND_BRIEF


def ask(prompt):
    for attempt in range(3):
        for model in worker.gemini_models():
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": worker.GEMINI_KEY}, timeout=180,
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json"}})
                r.raise_for_status()
                out = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                out = out[0] if isinstance(out, list) else out
                words = sum(len(b["narration"].split()) for b in out["beats"])
                spoken = " ".join([out["hook"]] + [b["narration"] for b in out["beats"]]).lower()
                if any(x in spoken.replace("\u2019", "'") for x in fx.BANNED):
                    print(f"[WARN] {model}: cliche phrase")
                    continue
                if (60 <= words <= 130 and all(b["keyword"] for b in out["beats"])
                        and all(out[k] for k in ("topic", "title", "description", "tags"))):
                    return out
                print(f"[WARN] {model}: bad script ({words} words)")
            except Exception as e:
                print(f"[WARN] {model}: {type(e).__name__}")
        time.sleep(60 * (attempt + 1))
    raise SystemExit("Gemini failed. Nothing uploaded.")


def audit(public, data):
    """Stats update; 24h+ purane kamzor Short ka title/description sirf ek baar behtar karo."""
    ids = list(data)[-50:]
    if not ids:
        return
    try:
        items = public.videos().list(part="snippet,statistics", id=",".join(ids)).execute()["items"]
    except Exception as e:
        print(f"[WARN] Audit skipped: {type(e).__name__}")
        return
    old = []
    for v in items:
        row = data[v["id"]]
        row["views"] = int(v["statistics"].get("viewCount", 0))
        row["title"] = v["snippet"]["title"]
        if now() - dt.datetime.fromisoformat(row["date"]) >= dt.timedelta(hours=24):
            old.append(v)
    if len(old) < 5:
        return
    median = statistics.median(data[v["id"]]["views"] for v in old)
    weak = [v for v in old if data[v["id"]]["views"] < median / 2 and not data[v["id"]].get("revised")]
    for v in weak[:1]:
        sn = v["snippet"]
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{worker.gemini_models()[0]}:generateContent",
                headers={"x-goog-api-key": worker.GEMINI_KEY}, timeout=180,
                json={"contents": [{"parts": [{"text":
                      "Rewrite the title (max 60 chars) and description of this low-view YouTube Short. "
                      "Stay truthful. Return JSON with keys title, description.\n"
                      f"Title: {sn['title']}\nDescription: {sn.get('description', '')}"}]}],
                      "generationConfig": {"responseMimeType": "application/json"}})
            r.raise_for_status()
            new = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            snippet = {"title": short_title(new["title"]), "description": clean(new["description"])[:4900],
                       "tags": sn.get("tags", []), "categoryId": sn["categoryId"]}
            owner().videos().update(part="snippet", body={"id": v["id"], "snippet": snippet}).execute()
            data[v["id"]]["revised"] = True
            print(f"   SEO updated: {v['id']}")
        except Exception as e:
            print(f"[WARN] SEO update failed: {type(e).__name__}")


def script(public, data):
    mature = sorted((r for r in data.values() if "views" in r
                     and now() - dt.datetime.fromisoformat(r["date"]) >= dt.timedelta(hours=24)),
                    key=lambda r: r["views"], reverse=True)
    used = registry.load_topics()[-100:]
    return ask(f"""You write original English YouTube Shorts. Niche: {NICHE}
{trends.format_brief(trend_brief(public)) or 'Trending Shorts now: ' + str(trending_titles(public))}
Use only tags relevant to your exact topic; never stuff unrelated trending tags.
Our best: {[r['title'] for r in mature[:5]]}. Our weakest: {[r['title'] for r in mature[-5:]]}.
Never repeat these topics: {used}
{shift.guidance()}
Write a 30-45 second Short, 80-110 spoken words in total, about a true story. No invented facts.
Hook: the first sentence is under 12 words and states a concrete, strange, true detail (a number,
object, place or action). No greeting, no vague teasing. Suspense: raise a
question in beat 1, withhold the answer until the final beat, every beat
ends pulling into the next; never announce the ending early.
Write like a person telling a friend: short sentences, plain words. Each beat adds a new fact or turn.
Never use these worn-out phrases: {", ".join(fx.BANNED)}.
The last line should lead naturally back to the first.
Return JSON: hook (3-5 words of on-screen text, not a copy of the title), topic, title (max 60 chars), description (2-3 sentences), tags (10 strings),
beats: 6-8 objects {{"narration": "one or two sentences", "keyword": "three comma-separated concrete stock footage searches", "photo": "Wikimedia Commons search for a real photo, portrait or map of this exact case (short name only), or empty string"}}""")


def render(beats, hook):
    worker.W, worker.H = 1080, 1920
    words, used, videos, audios, offset = [], set(), [], [], 0.0
    for i, beat in enumerate(beats):
        idx = f"h{i}"
        timing = worker.voice(beat["narration"], idx)
        length = worker.duration(f"work/v{idx}.wav")
        words += [(w, a + offset, b + offset) for w, a, b in timing]
        photo, meta = visuals.archive_photo_with_meta(beat.get("photo")) \
            if beat.get("photo") else (None, None)
        if photo:
            if meta:
                asset_manifest.add_asset(worker.ASSETS, **meta)
            fx.photo_scene(idx, photo, length, i % 2 == 0)
        else:
            worker.scene_video(idx, beat["keyword"], length, used,
                               narration=beat.get("narration", ""),
                               heading=hook,
                               photo_query=beat.get("photo", ""))
        videos.append(f"work/s{idx}.mp4")
        audios.append(f"work/v{idx}.wav")
        offset += length
    worker.concat(videos, "work/video.mp4")
    worker.concat(audios, "work/audio.wav")
    fx.captions(words, hook)
    bed = worker.music_bed(offset, worker.MOOD)
    inputs = ["-i", "work/video.mp4", "-i", "work/audio.wav"]
    graph = ("[0:v]" + fxmotion.grade_filter(
        vertical=True, captions_path=worker.captions_filter()) + "[v];")
    if bed:
        inputs += ["-stream_loop", "-1", "-i", bed]
        graph += worker.audio_mix_graph()
    else:
        graph += worker.voice_only_graph()
    try:
        worker.run(*inputs, "-filter_complex", graph, "-map", "[v]",
                   "-map", "[a]", "-t", f"{offset:.3f}", "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "22", "-c:a", "aac",
                   "-b:a", "192k", "-movflags", "+faststart", "short.mp4")
    except Exception:
        worker.run("-i", "work/video.mp4", "-i", "work/audio.wav",
                   "-vf", fxmotion.grade_filter(
                       vertical=True, captions_path=worker.captions_filter()),
                   "-map", "0:v", "-map", "1:a", "-t", f"{offset:.3f}",
                   "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                   "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                   "short.mp4")


def upload(pack):
    gate = worker.validate_short_file("short.mp4")
    if not gate["ok"]:
        raise SystemExit(f"Shorts gate failed: {gate['issues']} "
                         f"({gate['fix']}); not uploading a non-Short")
    body = {
        "snippet": {"title": short_title(pack["title"]), "categoryId": "24",
                    "tags": trends.recommend_tags(pack.get("tags", []),
                    TREND_BRIEF.get("top_tags", []),
                    topic=pack.get("topic", ""),
                    title=pack.get("title", ""), niche=NICHE,
                    max_tags=10, max_chars=300),
                    "description": seo.clip_description(
                        {"part": 1, "total": 1}, pack, "")},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    media = MediaFileUpload("short.mp4", mimetype="video/mp4", resumable=True)
    res = owner().videos().insert(part="snippet,status", body=body, media_body=media).execute(num_retries=5)
    print(f"[OK] Short uploaded: https://youtu.be/{res['id']}")
    return res["id"], body["snippet"]["title"]


def make_one(public, data):
    pack = None
    for attempt in range(2):  # duplicate topic aaye to ek dafa naya try
        candidate = script(public, data)
        score, issues = quality.score_short(candidate, registry.load_topics())
        print(f"   short quality: {score}/100 {issues}")
        if not any(i.startswith("duplicate") for i in issues):
            pack = candidate
            break
    if pack is None:
        print("[WARN] Short skipped: duplicate topic")
        return "skip"
    worker.ASSETS = asset_manifest.new_manifest(pack.get("topic", ""))
    worker.MOOD = mood.select_mood(
        " ".join(b.get("narration", "") for b in pack.get("beats", [])),
        topic=pack.get("topic", ""), title=pack.get("title", ""))
    print(f"   mood: {worker.MOOD}")
    render(pack["beats"], pack["hook"])
    asset_manifest.save_manifest(worker.ASSETS)
    if os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes"):
        print("[OK] Dry run: short.mp4 ready, no upload")
        return "dry"
    try:
        video_id, title = upload(pack)
        uploads.record_status("short", "uploaded", detail=video_id)
    except Exception as e:
        error_class = uploads.classify_error(e)
        print(f"[WARN] Short upload failed ({error_class}): {e}")
        print(f"   Next step: {uploads.NEXT_STEPS[error_class]}")
        uploads.record_status("short", "failed", error_class, str(e))
        return "limit" if error_class in ("upload_limit", "quota") else "failed"
    data[video_id] = {"topic": pack["topic"], "title": title, "date": now().isoformat()}
    save(data)
    registry.record_topic(pack["topic"], video_id, kind="short",
                          extra={"trend": trends.snapshot(
                              TREND_BRIEF, pack.get("tags", []),
                              title)})
    return "uploaded"


def main():
    os.makedirs("work", exist_ok=True)
    public = build("youtube", "v3", developerKey=os.environ["YOUTUBE_API_KEY"])
    data = load()
    dry = os.environ.get("DRY_RUN", "").lower() in ("1", "true", "yes")
    if not dry:
        audit(public, data)
        save(data)
    # Muhammad: din mein 15-20 Shorts. Schedule din mein 2 runs hai,
    # is liye har run mein 8 alag trending topics par Shorts banti hain.
    per_run = 1 if dry else max(1, min(10, int(
        os.environ.get("SHORTS_PER_RUN", "8"))))
    done = 0
    for n in range(per_run):
        print(f"--- Short {n + 1}/{per_run} ---", flush=True)
        try:
            result = make_one(public, data)
        except Exception as e:
            print(f"[WARN] Short {n + 1} failed: {type(e).__name__}: {e}")
            result = "failed"
        if result == "uploaded":
            done += 1
        if result in ("limit", "dry"):
            print(f"[STOP] {result}: baqi Shorts aglay run mein")
            break
    print(f"[OK] Shorts uploaded this run: {done}/{per_run}")
    uploads.cleanup_tracked({"shorts.json"})


if __name__ == "__main__":
    main()
