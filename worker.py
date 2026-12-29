import asyncio, datetime as dt, json, os, random, subprocess, textwrap, time, urllib.parse
import requests, edge_tts
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageEnhance, ImageOps
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ENV = os.environ
GEMINI_KEY = ENV["GEMINI_API_KEY"]
PIXABAY_KEY = ENV["PIXABAY_API_KEY"]
NICHE = ENV.get("NICHE_QUERY", "AI automation tools")
PRIVACY = ENV.get("PRIVACY", "private")
VOICE = "en-US-ChristopherNeural"
HISTORY = "used_topics.json"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H, FPS = 1920, 1080, 30


def run(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration", "-of", "csv=p=0", path])
    return float(out)


def history():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


# ---------- 1. Trend research ----------
def trending_titles():
    try:
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)
        yt = build("youtube", "v3", developerKey=ENV["YOUTUBE_API_KEY"])
        res = yt.search().list(part="snippet", q=NICHE, type="video", order="viewCount",
                               publishedAfter=since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                               relevanceLanguage="en", maxResults=15).execute()
        ids = ",".join(i["id"]["videoId"] for i in res["items"])
        top = yt.videos().list(part="snippet", id=ids).execute()["items"]
        return [{"title": v["snippet"]["title"], "tags": v["snippet"].get("tags", [])[:8]} for v in top]
    except Exception as e:
        print(f"[WARN] Trend search failed: {type(e).__name__}")
        return []


def search_suggestions():
    found = []
    for seed in (NICHE, "mystery of", "unsolved", "what happened to"):
        try:
            r = requests.get("https://suggestqueries.google.com/complete/search", timeout=15,
                             params={"client": "firefox", "ds": "yt", "hl": "en", "q": seed})
            found += r.json()[1][:8]
        except Exception as e:
            print(f"[WARN] Suggestions: {type(e).__name__}")
    return found


# ---------- Self-learning: apni videos ki performance ----------
def performance():
    try:
        yt = build("youtube", "v3", developerKey=ENV["YOUTUBE_API_KEY"])
        seed = yt.videos().list(part="snippet", id=ENV.get("SEED_VIDEO", "RZbtEqOhJHE")).execute()
        channel = seed["items"][0]["snippet"]["channelId"]
        info = yt.channels().list(part="contentDetails", id=channel).execute()
        playlist = info["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        items = yt.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50).execute()
        ids = ",".join(i["contentDetails"]["videoId"] for i in items["items"])
        videos = yt.videos().list(part="snippet,statistics", id=ids).execute()["items"]
        now, rows = dt.datetime.now(dt.timezone.utc), []
        for v in videos:
            born = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            age = (now - born).total_seconds() / 86400
            if age >= 2 and "#Shorts" not in v["snippet"]["title"]:  # nayi video ko views jama karne ka waqt dein
                rows.append((round(int(v["statistics"].get("viewCount", 0)) / age, 1), v["snippet"]["title"]))
        rows.sort(reverse=True)
        if len(rows) < 6:
            print(f"   learning: abhi data kam hai ({len(rows)} videos)")
            return ""
        print(f"   learning from {len(rows)} videos, best: {rows[0][1]}")
        return (f"Our channel results as (views per day, title). Best: {rows[:5]}. Worst: {rows[-5:]}. "
                "Work out what the best ones share (subject, angle, title style) and build on it with a new topic. "
                "Avoid the patterns of the worst ones.")
    except Exception as e:
        print(f"[WARN] Learning skipped: {type(e).__name__}")
        return ""


# ---------- 2. Script + SEO ----------
def gemini_pack():
    prompt = f"""You write original English YouTube documentaries.
Niche: {NICHE}
Top videos this week with their tags (inspiration only, never copy): {trending_titles()}
What people type into YouTube search: {search_suggestions()}
Already covered, do not repeat: {history()[-50:]}
{performance()}
Write an 8-10 minute documentary with a fresh angle, a strong hook and real insight.
Do not invent statistics, quotes or events.
Retention rules: open on the most surprising true moment, with no greeting or channel intro.
Raise a question in the first 15 seconds and answer it near the end. Re-hook the viewer every 3-4 scenes.
End with a specific question for the comments and a short invitation to subscribe.
The title must create curiosity and stay truthful.
SEO rules: pick a specific well-known subject people already search for. Choose one primary search phrase,
put it at the start of the title (max 60 chars), in the first sentence of the description and as the first tag.
Mix exact, related and long-tail tags. Say the primary phrase aloud in the first scene.
Thumbnail rules: thumb_text is 2-4 punchy words that add to the title instead of repeating it.
thumb_prompt shows ONE large clear subject on the right side, dramatic light, dark empty left side.
thumb_keyword is a 1-2 word photo search for that subject.
Footage rules: stock sites have no footage of real events, so every "keyword" is 3 comma-separated searches
for concrete filmable things that match that narration, most specific first
(example: "vintage airplane cockpit, stormy ocean, radar screen"). No names, no abstract words.
Return JSON with keys:
topic, title (max 90 chars), thumb_text (2-4 words), thumb_keyword, thumb_prompt (cinematic, no text),
description (150-250 words), tags (15 strings), hashtags (5 strings),
short_title (max 70 chars), short_keyword (three comma-separated stock footage searches),
short_script: 80-100 spoken words for a vertical Short about the most gripping moment of this story;
start mid-action, stay truthful, end by saying the full story is on the channel
scenes: 18-24 objects {{"narration": "60-80 spoken words", "keyword": "three comma-separated stock footage searches", "heading": "2-5 word chapter name"}}"""
    text, obj = {"type": "STRING"}, lambda props: {"type": "OBJECT", "properties": props, "required": list(props)}
    texts = {"type": "ARRAY", "items": text}
    schema = obj({"topic": text, "title": text, "thumb_text": text, "thumb_prompt": text, "thumb_keyword": text,
                  "description": text, "short_title": text, "short_keyword": text,
                  "short_script": text, "tags": texts, "hashtags": texts,
                  "scenes": {"type": "ARRAY", "items": obj({"narration": text, "keyword": text, "heading": text})}})
    models = gemini_models()
    for round_no in range(6):
        for model in list(models):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": GEMINI_KEY},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json",
                                               "responseSchema": schema}},
                    timeout=240)
                if r.status_code != 200:
                    print(f"[WARN] {model}: HTTP {r.status_code}", flush=True)
                    if r.status_code in (400, 401, 403, 404):
                        print(r.text[:300])
                        models.remove(model)
                    continue
                pack = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                if isinstance(pack, list):
                    pack = pack[0]
                words = sum(len(x["narration"].split()) for x in pack["scenes"])
                if words < 800:
                    print(f"[WARN] {model}: script too short ({words} words)")
                    continue
                print(f"   script by {model}, {words} words")
                return pack
            except Exception as e:
                print(f"[WARN] {model}: {type(e).__name__}: {e}")
        if not models:
            break
        if round_no < 5:
            wait = 60 * (round_no + 1)
            print(f"   Gemini busy, {wait}s baad dobara...", flush=True)
            time.sleep(wait)
    raise SystemExit("Gemini failed. Nothing uploaded.")


def gemini_models():
    names = [ENV.get("GEMINI_MODEL"), "gemini-flash-latest", "gemini-flash-lite-latest"]
    try:  # is key par jo aur flash models available hain, woh backup
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                         headers={"x-goog-api-key": GEMINI_KEY}, params={"pageSize": 200}, timeout=30)
        skip = ("image", "tts", "live", "audio", "embedding", "preview", "latest", "omni")
        extra = [m["name"].split("/")[-1] for m in r.json()["models"]
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        names += sorted((n for n in extra if "flash" in n and not any(w in n for w in skip)),
                        reverse=True)[:4]
    except Exception as e:
        print(f"[WARN] Model list failed: {type(e).__name__}")
    return list(dict.fromkeys(n for n in names if n))


# ---------- 3. Voice + subtitles ----------
async def speak(text, path):
    words = []
    com = edge_tts.Communicate(text, VOICE, boundary="WordBoundary")
    with open(path, "wb") as f:
        async for c in com.stream():
            if c["type"] == "audio":
                f.write(c["data"])
            elif c["type"] == "WordBoundary":
                start = c["offset"] / 1e7
                words.append((c["text"], start, start + c["duration"] / 1e7))
    return words


def voice(text, idx):
    for attempt in range(4):
        try:
            words = asyncio.run(speak(text, f"work/v{idx}.mp3"))
            run("-i", f"work/v{idx}.mp3", "-ar", "48000", "-ac", "2", f"work/v{idx}.wav")
            return words
        except Exception as e:
            print(f"[WARN] TTS retry {attempt + 1}: {e}")
            time.sleep(10 * (attempt + 1))
    raise SystemExit("TTS failed")


def ts(sec):
    cs = int(sec * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def subtitles(words):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: D,DejaVu Sans,{80 if H > W else 64},&H00FFFFFF,&H00000000,&H80000000,-1,1,4,2,2,80,80,{520 if H > W else 100}

[Events]
Format: Layer, Start, End, Style, Text
"""
    with open("work/subs.ass", "w", encoding="utf-8") as f:
        f.write(head)
        for i in range(0, len(words), 4):
            group = words[i:i + 4]
            text = " ".join(w[0] for w in group).upper().replace("{", "").replace("}", "")
            f.write(f"Dialogue: 0,{ts(group[0][1])},{ts(group[-1][2])},D,{text}\n")


# ---------- 4. Stock footage ----------
def find_clips(keyword, used):
    ranked = []
    queries = [q.strip() for q in keyword.split(",") if q.strip()] + ["dark mystery"]
    for order, q in enumerate(queries):
        if len(ranked) >= 8:
            break
        try:
            r = requests.get("https://pixabay.com/api/videos/", timeout=30,
                             params={"key": PIXABAY_KEY, "q": q[:100], "per_page": 30, "safesearch": "true"})
            if r.status_code != 200:
                print(f"[WARN] Pixabay HTTP {r.status_code}: {r.text[:200]}")
                time.sleep(5)
                continue
            words = set(q.lower().split())
            for pos, h in enumerate(r.json()["hits"]):
                if h["id"] in used or any(h["id"] == x[1]["id"] for x in ranked):
                    continue
                match = sum(w in h.get("tags", "").lower() for w in words) / len(words)
                ranked.append(((order, -match, pos), h))
        except Exception as e:
            print(f"[WARN] Pixabay: {type(e).__name__}")
    ranked.sort(key=lambda x: x[0])
    return [h for _, h in ranked]


def scene_video(idx, keyword, seconds, used):
    parts, left = [], seconds
    for hit in find_clips(keyword, used):
        if left <= 0.05:
            break
        try:
            v = hit["videos"]
            url = v["large"]["url"] if 0 < v["large"]["width"] <= 1920 else v["medium"]["url"]
            raw, out = "work/raw.mp4", f"work/p{idx}_{len(parts)}.mp4"
            with requests.get(url, stream=True, timeout=60) as resp:
                resp.raise_for_status()
                with open(raw, "wb") as f:
                    for chunk in resp.iter_content(1 << 18):
                        f.write(chunk)
            run("-i", raw, "-t", f"{min(left, 5):.3f}", "-an", "-vf",
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", out)
            left -= duration(out)
            parts.append(out)
            used.add(hit["id"])
        except Exception as e:
            print(f"[WARN] Clip skipped: {type(e).__name__}")
    if not parts:
        raise SystemExit(f"No footage for '{keyword}'. Check PIXABAY_API_KEY.")
    i = 0
    while left > 0.05:  # footage kam ho to repeat
        clip = parts[i % len(parts)]
        parts.append(clip)
        left -= duration(clip)
        i += 1
    concat(parts, f"work/s{idx}.mp4", seconds)


def concat(files, out, seconds=None):
    with open("work/list.txt", "w") as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in files)
    limit = ["-t", f"{seconds:.3f}"] if seconds else []
    run("-f", "concat", "-safe", "0", "-i", "work/list.txt", *limit, "-c", "copy", out)


# ---------- 5. Render ----------
def render(scenes):
    words, used, videos, audios, offset = [], set(), [], [], 0.0
    for i, s in enumerate(scenes):
        print(f"   scene {i + 1}/{len(scenes)}", flush=True)
        s["start"] = offset
        timing = voice(s["narration"], i)
        length = duration(f"work/v{i}.wav")
        words += [(w, a + offset, b + offset) for w, a, b in timing]
        scene_video(i, s["keyword"], length, used)
        videos.append(f"work/s{i}.mp4")
        audios.append(f"work/v{i}.wav")
        offset += length
    concat(videos, "work/video.mp4")
    concat(audios, "work/audio.wav")
    subtitles(words)

    music = []
    if os.path.isdir("assets/music"):
        music = [f"assets/music/{m}" for m in os.listdir("assets/music") if m.endswith(".mp3")]
    inputs = ["-i", "work/video.mp4", "-i", "work/audio.wav"]
    graph = "[0:v]eq=contrast=1.06:saturation=1.1,vignette=PI/5,ass=work/subs.ass[v]"
    audio = "1:a"
    if music:
        inputs += ["-stream_loop", "-1", "-i", random.choice(music)]
        graph += ";[2:a]volume=0.08[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]"
        audio = "[a]"
    run(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", audio,
        "-t", f"{offset:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "final.mp4")


# ---------- Shorts (vertical) ----------
def make_short(pack):
    global W, H
    long_size, (W, H) = (W, H), (1080, 1920)
    try:
        words = voice(pack["short_script"], "short")
        length = duration("work/vshort.wav")
        scene_video("short", pack["short_keyword"], length, set())
        subtitles(words)
        run("-i", "work/sshort.mp4", "-i", "work/vshort.wav", "-vf", "ass=work/subs.ass",
            "-map", "0:v", "-map", "1:a", "-t", f"{length:.3f}", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-b:a", "192k", "short.mp4")
    finally:
        W, H = long_size


def upload_short(yt, pack, long_id):
    title = pack["short_title"].replace("<", "").replace(">", "")[:90] + " #Shorts"
    body = {
        "snippet": {"title": title, "categoryId": "28",
                    "description": f"Full documentary: https://youtu.be/{long_id}\n\n#Shorts #mystery"},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    media = MediaFileUpload("short.mp4", mimetype="video/mp4", resumable=True)
    res = yt.videos().insert(part="snippet,status", body=body, media_body=media).execute(num_retries=5)
    print(f"[OK] Short uploaded: https://youtu.be/{res['id']}")


# ---------- 6. Thumbnail ----------
def thumbnail_background(prompt, keyword):
    def save(url):
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        with open("work/bg.jpg", "wb") as f:
            f.write(r.content)
        Image.open("work/bg.jpg").verify()

    try:  # 1) AI image
        save("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:300])
             + "?width=1280&height=720&nologo=true")
        return print("   thumbnail: AI image")
    except Exception as e:
        print(f"[WARN] AI image failed: {type(e).__name__}")
    try:  # 2) real photo
        r = requests.get("https://pixabay.com/api/", timeout=30, params={
            "key": PIXABAY_KEY, "q": keyword[:100], "image_type": "photo",
            "orientation": "horizontal", "safesearch": "true"})
        save(r.json()["hits"][0]["largeImageURL"])
        return print("   thumbnail: Pixabay photo")
    except Exception as e:
        print(f"[WARN] Photo failed: {type(e).__name__}")
    run("-ss", "3", "-i", "work/video.mp4", "-frames:v", "1", "work/bg.jpg")


def thumbnail(text, prompt, keyword="mystery"):
    thumbnail_background(prompt, keyword)
    img = ImageOps.fit(Image.open("work/bg.jpg").convert("RGB"), (1280, 720))
    img = ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(1.25)).enhance(1.3)
    img = ImageEnhance.Sharpness(img).enhance(1.6)
    shade = Image.linear_gradient("L").rotate(-90).resize((900, 720))  # left dark, right clear
    img.paste((0, 0, 0), (0, 0), ImageChops.multiply(shade, Image.new("L", shade.size, 235)))
    draw = ImageDraw.Draw(img)
    lines = textwrap.wrap(text.upper(), 10)[:3] or ["MYSTERY"]
    size = 170
    while size > 60 and max(draw.textlength(x, ImageFont.truetype(FONT, size)) for x in lines) > 700:
        size -= 6
    font = ImageFont.truetype(FONT, size)
    step = int(size * 1.18)
    y = (720 - step * len(lines)) // 2
    for n, line in enumerate(lines):
        if n == len(lines) - 1:  # aakhri line red box mein
            draw.rectangle((40, y + 4, 80 + draw.textlength(line, font), y + step - 2), fill=(200, 10, 10))
        draw.text((60, y), line, font=font, stroke_width=7, stroke_fill="black",
                  fill=(255, 225, 0) if n == 0 else "white")
        y += step
    img.save("thumbnail.jpg", quality=92)


# ---------- 7. Upload ----------
def upload(pack):
    creds = Credentials(None, refresh_token=ENV["YT_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=ENV["YT_CLIENT_ID"], client_secret=ENV["YT_CLIENT_SECRET"])
    yt = build("youtube", "v3", credentials=creds)
    tags, size = [], 0
    for t in pack["tags"]:
        t = t.replace("<", "").replace(">", "").strip()
        if t and size + len(t) + 3 <= 450:
            tags.append(t)
            size += len(t) + 3
    tail = " ".join("#" + h.lstrip("#").replace(" ", "") for h in pack["hashtags"][:5])
    clean = lambda s: s.replace("<", "").replace(">", "")
    chapters = "\n".join(
        f"{int(x['start']) // 60}:{int(x['start']) % 60:02d} {x.get('heading', 'Next')}"
        for x in pack.get("scenes", [])[::4])
    body = {
        "snippet": {"title": clean(pack["title"])[:100], "tags": tags, "categoryId": "28",
                    "description": clean(f"{pack['description']}\n\n{chapters}\n\n{tail}")[:4900]},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    media = MediaFileUpload("final.mp4", mimetype="video/mp4", chunksize=8 << 20, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk(num_retries=5)
    print(f"[OK] Uploaded: https://youtu.be/{response['id']}")
    topics = history() + [pack["topic"]]  # file kholne se PEHLE parhein
    with open(HISTORY, "w", encoding="utf-8") as f:
        json.dump(topics, f, indent=2)
    try:
        yt.thumbnails().set(videoId=response["id"], media_body=MediaFileUpload("thumbnail.jpg")).execute()
    except Exception as e:
        print(f"[WARN] Thumbnail failed (channel phone verify karein): {e}")
    return yt, response["id"]


def main():
    os.makedirs("work", exist_ok=True)
    print("1) Script + SEO", flush=True)
    pack = gemini_pack()
    print("2) Voice, footage, render", flush=True)
    render(pack["scenes"])
    print("3) Thumbnail", flush=True)
    thumbnail(pack["thumb_text"], pack["thumb_prompt"], pack.get("thumb_keyword", "mystery"))
    print("4) Upload", flush=True)
    yt, video_id = upload(pack)
    print("5) Short", flush=True)
    try:  # Short fail ho to bhi lambi video wala run kamyab rahe
        make_short(pack)
        upload_short(yt, pack, video_id)
    except (Exception, SystemExit) as e:
        print(f"[WARN] Short failed: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
