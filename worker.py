import asyncio, datetime as dt, json, os, random, re, subprocess, textwrap, time, urllib.parse
import requests, edge_tts
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageEnhance, ImageOps, ImageStat
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

import assets as asset_manifest
import brain
import captions as caption_mod
import clips
import demand
import fxmotion
import mood
import quality
import registry
import seo
import shift
import strategy
import trends
import uploads
import viral
import visuals

ENV = os.environ
GEMINI_KEY = ENV["GEMINI_API_KEY"]
PIXABAY_KEY = ENV["PIXABAY_API_KEY"]
NICHE = ENV.get("NICHE_QUERY", "unsolved mysteries documentary")
PRIVACY = ENV.get("PRIVACY", "private")
VOICE = ENV.get("VOICE", "en-US-ChristopherNeural")
VOICE_RATE = ENV.get("VOICE_RATE", "-4%")
VOICE_PITCH = ENV.get("VOICE_PITCH", "-2Hz")
SCRIPT_PASSES = max(1, int(ENV.get("SCRIPT_PASSES", "3")))
QUALITY_GATE = ENV.get("QUALITY_GATE", "private")  # private | skip | off
QUALITY_MIN_SCORE = int(ENV.get("QUALITY_MIN_SCORE", "60"))
PLAN = {}  # brain ka chuna hua style plan, upload ke baad record hota hai
TREND_BRIEF = {}  # is run ka trend snapshot, registry mein record hota hai
ASSETS = asset_manifest.new_manifest()  # copyright/license manifest
MOOD = "suspense"  # is video ka music mood
SHIFT = {}  # content-shift decision is run ke liye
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
    """Long + Shorts ke tamam purane topics (unified registry)."""
    return registry.load_topics()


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


def trend_brief():
    """Cached trend intelligence (quota-aware). {} par purana tareeqa."""
    global TREND_BRIEF
    if TREND_BRIEF:
        return TREND_BRIEF
    try:
        yt = build("youtube", "v3", developerKey=ENV["YOUTUBE_API_KEY"])
        TREND_BRIEF = trends.get_trend_brief(
            NICHE,
            fetch_fn=lambda niche: trends.fetch_trending_videos(yt, niche))
    except Exception as e:
        print(f"[WARN] Trend brief skipped: {type(e).__name__}")
        TREND_BRIEF = {}
    if TREND_BRIEF:
        print(f"   trends: {TREND_BRIEF.get('sample_size')} videos analysed, "
              f"top tags {[t['tag'] for t in TREND_BRIEF.get('top_tags', [])[:5]]}")
    return TREND_BRIEF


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
def pack_schema():
    text = {"type": "STRING"}
    obj = lambda props: {"type": "OBJECT", "properties": props,
                         "required": list(props)}
    texts = {"type": "ARRAY", "items": text}
    return obj({"topic": text, "title": text, "thumb_text": text,
                "thumb_prompt": text, "thumb_keyword": text,
                "description": text, "hook": text, "mood": text,
                "short_title": text,
                "short_keyword": text, "short_script": text,
                "tags": texts, "hashtags": texts, "sources": texts,
                "pinned_comment": text,
                "clip_parts": {"type": "ARRAY", "items": obj(
                    {"title": text, "hook": text, "script": text,
                     "keyword": text, "photo": text})},
                "scenes": {"type": "ARRAY", "items": obj(
                    {"narration": text, "keyword": text, "heading": text,
                     "photo": text})}})


def call_gemini_json(prompt, schema=None, rounds=3):
    """Ek Gemini JSON call, model fallback ke saath. Fail ho to None."""
    models = gemini_models()
    for round_no in range(rounds):
        for model in list(models):
            try:
                config = {"responseMimeType": "application/json"}
                if schema:
                    config["responseSchema"] = schema
                strategy.record_usage("gemini_calls", 1)
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": GEMINI_KEY},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": config}, timeout=240)
                if r.status_code != 200:
                    print(f"[WARN] {model}: HTTP {r.status_code}", flush=True)
                    if r.status_code in (400, 401, 403, 404):
                        models.remove(model)
                    continue
                out = json.loads(
                    r.json()["candidates"][0]["content"]["parts"][0]["text"])
                return out[0] if isinstance(out, list) else out
            except Exception as e:
                print(f"[WARN] {model}: {type(e).__name__}: {e}")
        if not models or round_no == rounds - 1:
            break
        time.sleep(60 * (round_no + 1))
    return None


def review_pack(pack):
    """Critic pass: fact-risk + retention check, phir revised pack.

    SCRIPT_PASSES=1 par band. Gemini fail ho to purana pack hi rehta hai.
    """
    for pass_no in range(2, SCRIPT_PASSES + 1):
        score, issues = quality.score_package(pack, history())
        prompt = f"""You are a strict documentary editor and fact-checker.
Review this YouTube video pack and return a REVISED version in the same JSON shape.
Known quality issues (score {score}/100): {issues}
Rules: remove or soften any unverifiable claim, statistic, quote or date;
never invent facts. Strengthen the first scene hook (concrete strange true
detail in the first sentence, no greeting). Add an open loop every 3-4 scenes. Suspense structure is mandatory: spoken hook + on-screen hook text in scene 1, an open question in the first 15 seconds, a mid-video re-hook, and the payoff/evidence beat near the end. Never make the ending predictable early. Keep hook (3-6 on-screen words) and mood (one of suspense, dramatic, dark, tense, calm, investigative, hopeful) fields.
Cut cliche phrases. Title: specific, curiosity, truthful, max 60 chars, never
start with a generic prefix like "Unsolved Mysteries Documentary:".
thumb_text: 2-4 words that add to the title. Keep topic the same.
Keep 18-24 scenes of 60-80 spoken words each, each with keyword, heading and
photo (Wikimedia Commons search for a real photo/map of this case, or "").
Keep sources (real source names/URLs you based facts on, never invented),
pinned_comment (one engaging question), and clip_parts: 3 standalone Shorts
parts, each with title, hook (3-5 words), script (80-100 words, own hook,
ends by pointing to the full video), keyword and photo.
Pack: {json.dumps(pack)[:24000]}"""
        revised = call_gemini_json(prompt, pack_schema(), rounds=2)
        if not revised or quality.script_words(revised) < 800:
            print(f"   review pass {pass_no}: no usable revision, keeping draft")
            break
        new_score, _ = quality.score_package(revised, history())
        print(f"   review pass {pass_no}: score {score} -> {new_score}")
        if new_score >= score:
            pack = revised
        else:
            break
    return pack


def content_shift():
    """Recent mature videos weak hon to cluster shift karo (cooldown ke saath)."""
    global SHIFT
    if SHIFT:
        return SHIFT
    try:
        data = brain.load()
        videos = [{"views": v.get("views", 0), "age_days": v.get("age", 0),
                   "cluster": (v.get("plan") or {}).get("cluster"),
                   "published_at": v.get("published_at", "")}
                  for v in data.get("videos", {}).values()]
        state = shift.load_state()
        SHIFT = shift.decide_shift(videos, state)
        shift.save_state(shift.apply_shift(state, SHIFT))
        print(f"   content shift: {SHIFT['from']} -> {SHIFT['to']} "
              f"({SHIFT['reason']})")
    except Exception as e:
        print(f"[WARN] Content shift skipped: {type(e).__name__}")
        SHIFT = {"shift": False, "to": shift.DEFAULT_CLUSTER,
                 "reason": "unavailable"}
    return SHIFT


def gemini_pack():
    global PLAN, SCRIPT_PASSES, MOOD
    plan_budget = strategy.budget_plan(script_passes=SCRIPT_PASSES,
                                       clips_per_long=clips.clips_per_long())
    if plan_budget["mode"] != "normal":
        print(f"[WARN] Free-tier budget {plan_budget['mode']}: "
              f"usage {plan_budget['usage']} caps {plan_budget['caps']}; "
              f"script passes -> {plan_budget['script_passes']}")
        SCRIPT_PASSES = plan_budget["script_passes"]
    try:
        guidance, PLAN = brain.study(NICHE)
    except Exception as e:
        print(f"[WARN] Brain skipped: {type(e).__name__}")
        guidance, PLAN = performance(), {}
    prompt = f"""You write original English YouTube documentaries.
Niche: {NICHE}
{trends.format_brief(trend_brief()) or "Top videos this week: " + str(trending_titles())}
What people type into YouTube search: {search_suggestions()}
Already covered, do not repeat or re-angle these cases: {history()[-80:]}
{guidance}
{strategy.angle_guidance()}
{shift.guidance(decision=content_shift())}
{strategy.packaging_guidance()}
Write an 8-10 minute documentary with a fresh angle, a strong hook and real insight.
Do not invent statistics, quotes or events.
Retention rules: HOOK FIRST. Scene 1 opens mid-action on the most surprising
true moment (concrete number/object/place), no greeting or channel intro, and
hook is 3-6 on-screen words. Raise an open question in the first 15 seconds,
withhold the answer, re-hook at the midpoint with new evidence, and pay off
near the end. Suspense throughout: never state the ending early, never make
the next scene predictable, every scene ends pulling into the next.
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
description (150-250 words: detail first, primary search phrase in first sentence), hook (3-6 on-screen words), mood (one of suspense, dramatic, dark, tense, calm, investigative, hopeful), tags (15 relevant strings), hashtags (8 relevant strings),
short_title (max 70 chars), short_keyword (three comma-separated stock footage searches),
short_script: 80-100 spoken words for a vertical Short about the most gripping moment of this story;
start mid-action, stay truthful, end by saying the full story is on the channel
sources: 3-6 real source names/URLs the facts come from (never invent a URL)
pinned_comment: one specific question that invites theories in the comments
clip_parts: exactly 3 standalone vertical Shorts parts from distinct moments,
each with title (max 60 chars), hook (3-5 on-screen words), script
(80-100 spoken words, starts mid-action, truthful, ends pointing to the
full documentary), keyword (three comma-separated stock searches) and
photo (Wikimedia search or empty string)
scenes: 18-24 objects {{"narration": "60-80 spoken words", "keyword": "three comma-separated stock footage searches", "heading": "2-5 word chapter name", "photo": "Wikimedia Commons search for a real photo, portrait or map of this exact case, or empty string"}}"""
    for attempt in range(3):
        pack = call_gemini_json(prompt, pack_schema(), rounds=2)
        if not pack:
            break
        words = quality.script_words(pack)
        if words < 800:
            print(f"[WARN] script too short ({words} words), retrying")
            continue
        print(f"   draft script, {words} words")
        pack = review_pack(pack)
        pack["title"] = quality.clean_title(pack.get("title", ""))
        pack["_trend_brief"] = trend_brief()
        MOOD = mood.select_mood(
            " ".join(s.get("narration", "") for s in pack.get("scenes", [])),
            topic=pack.get("topic", ""), title=pack["title"],
            env={**ENV, "MUSIC_MOOD": pack.get("mood", "")}
            if pack.get("mood") in mood.MOODS else ENV)
        pack["_mood"] = MOOD
        pack["_cluster"] = content_shift().get("to")
        if PLAN is not None:
            PLAN = {**PLAN, "cluster": pack["_cluster"], "mood": MOOD}
        print(f"   mood: {MOOD}, cluster: {pack['_cluster']}")
        pack["hashtags"] = [h.lstrip("#") for h in
                            quality.clean_hashtags(pack.get("hashtags", []))]
        pack["tags"] = trends.recommend_tags(
            pack.get("tags", []), trend_brief().get("top_tags", []),
            topic=pack.get("topic", ""), title=pack["title"], niche=NICHE)
        pack["_strategy"] = strategy.score_topic(
            pack.get("topic", ""), pack["title"], pack["tags"],
            trend_brief=trend_brief())
        print(f"   strategy: {pack['_strategy']['total']}/100 "
              f"({pack['_strategy']['angle']}) "
              f"{pack['_strategy']['reasons']}")
        return pack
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
    com = edge_tts.Communicate(text, VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH,
                               boundary="WordBoundary")
    with open(path, "wb") as f:
        async for c in com.stream():
            if c["type"] == "audio":
                f.write(c["data"])
            elif c["type"] == "WordBoundary":
                start = c["offset"] / 1e7
                words.append((c["text"], start, start + c["duration"] / 1e7))
    return words


def voice(text, idx):
    """Sentence by sentence, darmiyan mein natural pause: zyada human lagta hai."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    for attempt in range(4):
        try:
            if len(sentences) <= 1:
                words = asyncio.run(speak(text, f"work/v{idx}.mp3"))
                run("-i", f"work/v{idx}.mp3", "-ar", "48000", "-ac", "2",
                    f"work/v{idx}.wav")
                return words
            words, parts, offset = [], [], 0.0
            pause = float(ENV.get("VOICE_PAUSE_SECONDS", "0.35"))
            for n, sentence in enumerate(sentences):
                timing = asyncio.run(speak(sentence, f"work/v{idx}_{n}.mp3"))
                run("-i", f"work/v{idx}_{n}.mp3", "-ar", "48000", "-ac", "2",
                    f"work/v{idx}_{n}.wav")
                words += [(w, a + offset, b + offset) for w, a, b in timing]
                parts.append(f"work/v{idx}_{n}.wav")
                offset += duration(parts[-1])
                if n < len(sentences) - 1 and pause > 0:
                    silence = f"work/v{idx}_sil{n}.wav"
                    run("-f", "lavfi", "-i",
                        "anullsrc=channel_layout=stereo:sample_rate=48000",
                        "-t", f"{pause:.2f}", silence)
                    parts.append(silence)
                    offset += pause
            concat(parts, f"work/v{idx}.wav")
            return words
        except Exception as e:
            print(f"[WARN] TTS retry {attempt + 1}: {e}")
            time.sleep(10 * (attempt + 1))
    raise SystemExit("TTS failed")


def music_bed(seconds, mood_name=None):
    """Mood-matched copyright-free bed.

    Owner-licensed assets/music wins (file named after the mood first);
    otherwise a procedural ffmpeg mood bed is generated. YouTube Audio
    Library has no API download and is never scraped.
    """
    if ENV.get("BACKGROUND_MUSIC", "on").lower() == "off":
        return None
    mood_name = mood_name or MOOD
    if os.path.isdir("assets/music"):
        tracks = [f"assets/music/{m}" for m in os.listdir("assets/music")
                  if m.lower().endswith((".mp3", ".wav", ".m4a"))]
        if tracks:
            matching = [x for x in tracks
                        if mood_name in os.path.basename(x).lower()]
            track = random.choice(matching or tracks)
            asset_manifest.add_asset(
                ASSETS, "music", "assets/music (owner-supplied)",
                "owner-licensed", identifier=os.path.basename(track))
            print(f"   music: licensed asset {os.path.basename(track)} "
                  f"(mood {mood_name})")
            return track
    bed = "work/ambient.wav"
    try:
        run(*mood.bed_command(mood_name, seconds, bed))
        asset_manifest.add_asset(
            ASSETS, "music", f"ffmpeg procedural {mood_name} bed",
            "procedural", identifier=f"ambient-{mood_name}.wav")
        print(f"   music: procedural {mood_name} bed (copyright-free)")
        return bed
    except Exception as e:
        print(f"[WARN] Mood bed failed: {type(e).__name__}")
        return None


def audio_mix_graph(voice_label="1:a", music_label="2:a"):
    """Enhanced voice + ducked mood bed + -14 LUFS (see mood.py)."""
    return mood.mix_graph(voice_label, music_label, ENV)


def voice_only_graph(voice_label="1:a"):
    return mood.voice_only_graph(voice_label, ENV)


def ts(sec):
    cs = int(sec * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def subtitles(words, hook=None):
    """Animated karaoke captions (CAPTIONS=off par khaali file)."""
    if caption_mod.captions_enabled():
        caption_mod.write_ass("work/subs.ass", words, W, H, hook=hook,
                              style=caption_mod.caption_style())
    else:
        caption_mod.write_ass("work/subs.ass", [], W, H)


def captions_filter():
    return "work/subs.ass" if caption_mod.captions_enabled() else None


# ---------- 4. Stock footage ----------
def find_clips(keyword, used, narration="", heading=""):
    """Sirf relevant clips. Generic filler pehle resort nahi hai.

    Har hit ko viral.clip_relevance se score kiya jata hai; threshold
    se neeche wali clips reject hoti hain. Queries concrete se shuru
    hoti hain (viral.better_queries); "dark mystery" jaisi generic
    search sirf tab jab CLIP_GENERIC_FALLBACK=on ho.
    """
    accepted_all, seen = [], set()
    queries = viral.better_queries(keyword, narration, heading)
    if ENV.get("CLIP_GENERIC_FALLBACK", "off").lower() == "on":
        queries = queries + ["dark mystery"]
    for q in queries:
        if len(accepted_all) >= 8:
            break
        try:
            strategy.record_usage("pixabay_calls", 1)
            r = requests.get("https://pixabay.com/api/videos/", timeout=30,
                             params={"key": PIXABAY_KEY, "q": q[:100],
                                     "per_page": 30, "safesearch": "true"})
            if r.status_code != 200:
                print(f"[WARN] Pixabay HTTP {r.status_code}: {r.text[:200]}")
                time.sleep(5)
                continue
            hits = [h for h in r.json().get("hits", [])
                    if h.get("id") not in seen]
            seen.update(h.get("id") for h in hits)
            accepted, rejected = viral.rank_clips(q, hits, used)
            if rejected:
                print(f"   clips '{q}': {len(accepted)} relevant, "
                      f"{len(rejected)} rejected (best rejected "
                      f"{rejected[0]['_relevance']}/100)")
            accepted_all += accepted
        except Exception as e:
            print(f"[WARN] Pixabay: {type(e).__name__}")
    accepted_all.sort(key=lambda h: h["_relevance"], reverse=True)
    return accepted_all


def fallback_visual(idx, heading, seconds):
    """Relevant clip na mile to irrelevant filler ki bajaye apni visual:
    dark gradient + chapter heading (map/timeline style card)."""
    img = Image.new("RGB", (W, H), (10, 12, 20))
    draw = ImageDraw.Draw(img)
    for y in range(H):  # vertical gradient
        shade = int(10 + 26 * y / max(H, 1))
        draw.line([(0, y), (W, y)], fill=(shade // 2, shade // 2, shade + 8))
    text = (heading or "The Evidence").upper()
    lines = textwrap.wrap(text, 18)[:3]
    size = 92 if W > H else 76
    font = ImageFont.truetype(FONT, size)
    y = H // 2 - size * len(lines) // 2
    for line in lines:
        width = draw.textlength(line, font)
        draw.text(((W - width) / 2, y), line, font=font,
                  fill=(255, 225, 0), stroke_width=5, stroke_fill="black")
        y += int(size * 1.2)
    path = f"work/i{idx}.png"
    img.save(path)
    asset_manifest.add_asset(ASSETS, "visual", "generated chapter card",
                             "procedural", identifier=text)
    filt = fxmotion.still_filter(W, H, seconds, fxmotion.fx_level(),
                                 zoom_in=True, fps=FPS)
    try:
        run("-i", path, "-vf", filt, "-c:v", "libx264", "-preset",
            "veryfast", "-crf", "23", f"work/s{idx}.mp4")
    except Exception:
        run("-i", path, "-vf",
            fxmotion.still_filter(W, H, seconds, "off", True, FPS),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            f"work/s{idx}.mp4")


def scene_video(idx, keyword, seconds, used, narration="", heading="", photo_query=""):
    parts, left = [], seconds
    for hit in find_clips(keyword, used, narration, heading):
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
            clip_seconds = min(left, 5)
            filt = fxmotion.stock_filter(W, H, clip_seconds,
                                         fxmotion.fx_level(),
                                         seed=len(parts), fps=FPS)
            try:
                run("-i", raw, "-t", f"{clip_seconds:.3f}", "-an", "-vf", filt,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", out)
            except Exception:  # FX fail ho to plain crop, render na ruke
                run("-i", raw, "-t", f"{clip_seconds:.3f}", "-an", "-vf",
                    fxmotion.plain_stock_filter(W, H, FPS),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", out)
            asset_manifest.add_asset(
                ASSETS, "stock_video", "Pixabay",
                "Pixabay Content License", identifier=hit.get("id", ""),
                url=hit.get("pageURL", ""))
            left -= duration(out)
            parts.append(out)
            used.add(hit["id"])
        except Exception as e:
            print(f"[WARN] Clip skipped: {type(e).__name__}")
    if not parts:
        # Irrelevant clip lagane se behtar: asal photo, warna apni
        # chapter-card visual. Video phir bhi banti hai, filler nahi.
        print(f"[WARN] No relevant clip for '{keyword}': "
              "using archive photo / chapter card instead")
        photo, meta = visuals.archive_photo_with_meta(
            photo_query or heading) if (photo_query or heading) else (None, None)
        if photo:
            if meta:
                asset_manifest.add_asset(ASSETS, **meta)
            visuals.photo_scene(run, idx, photo, seconds, W, H,
                                zoom_in=True)
        else:
            fallback_visual(idx, heading or keyword, seconds)
        return
    i = 0
    while left > 0.05:  # footage kam ho to wahi clip naye crop/zoom ke saath
        clip = parts[i % len(parts)]
        variant = f"work/p{idx}_fill{i}.mp4"
        try:
            run("-i", clip, "-vf",
                f"crop=iw*0.82:ih*0.82:iw*{0.05 + 0.06 * (i % 3)}:ih*0.08,"
                f"scale={W}:{H},eq=contrast=1.05:saturation=0.92,fps={FPS},"
                "format=yuv420p",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                variant)
            parts.append(variant)
        except Exception:
            parts.append(clip)
        left -= duration(parts[-1])
        i += 1
    concat(parts, f"work/s{idx}.mp4", seconds)


def concat(files, out, seconds=None):
    with open("work/list.txt", "w") as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in files)
    limit = ["-t", f"{seconds:.3f}"] if seconds else []
    run("-f", "concat", "-safe", "0", "-i", "work/list.txt", *limit, "-c", "copy", out)


# ---------- 5. Render ----------
def render(scenes, hook=None, mood_name=None):
    words, used, videos, audios, offset = [], set(), [], [], 0.0
    for i, s in enumerate(scenes):
        print(f"   scene {i + 1}/{len(scenes)}", flush=True)
        s["start"] = offset
        timing = voice(s["narration"], i)
        length = duration(f"work/v{i}.wav")
        words += [(w, a + offset, b + offset) for w, a, b in timing]
        photo, meta = visuals.archive_photo_with_meta(s.get("photo")) \
            if s.get("photo") else (None, None)
        if photo:  # asal case photo/map, parallax zoom ke saath
            if meta:
                asset_manifest.add_asset(ASSETS, **meta)
            visuals.photo_scene(run, i, photo, length, W, H, zoom_in=i % 2 == 0)
        else:
            scene_video(i, s["keyword"], length, used,
                        narration=s.get("narration", ""),
                        heading=s.get("heading", ""),
                        photo_query=s.get("photo", ""))
        videos.append(f"work/s{i}.mp4")
        audios.append(f"work/v{i}.wav")
        offset += length
    concat(videos, "work/video.mp4")
    concat(audios, "work/audio.wav")
    subtitles(words, hook=hook)

    bed = music_bed(offset, mood_name)
    inputs = ["-i", "work/video.mp4", "-i", "work/audio.wav"]
    video_graph = ("[0:v]" + fxmotion.grade_filter(
        vertical=H > W, captions_path=captions_filter()) + "[v]")
    attempts = []
    if bed:
        attempts.append((inputs + ["-stream_loop", "-1", "-i", bed],
                         video_graph + ";" + audio_mix_graph()))
    attempts.append((inputs, video_graph + ";" + voice_only_graph()))
    attempts.append((inputs, video_graph))  # aakhri fallback: raw voice
    for attempt_inputs, graph in attempts:
        audio = "[a]" if "[a]" in graph else "1:a"
        try:
            run(*attempt_inputs, "-filter_complex", graph, "-map", "[v]",
                "-map", audio, "-t", f"{offset:.3f}", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", "22", "-c:a", "aac",
                "-b:a", "192k", "-movflags", "+faststart", "final.mp4")
            break
        except Exception as e:
            print(f"[WARN] Render audio fallback: {type(e).__name__}")
    else:
        raise SystemExit("Render failed")


# ---------- Shorts (vertical) / long-to-Shorts clip parts ----------
def probe_media(path):
    """ffprobe JSON dict; fail ho to {} (validation phir fail hogi)."""
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format",
             "-of", "json", path], text=True)
        return json.loads(out)
    except Exception as e:
        print(f"[WARN] ffprobe failed for {path}: {type(e).__name__}")
        return {}


def validate_short_file(path):
    """Upload se pehle true-Shorts gate: vertical + duration."""
    result = viral.probe_short(probe_media(path))
    print(f"   shorts gate {path}: ok={result['ok']} "
          f"{result.get('width')}x{result.get('height')} "
          f"{result.get('duration')}s {result['issues']}")
    return result


def vision_blocker_check(path="final.mp4"):
    """Optional Gemini vision: sampled frames mein irrelevant visuals?

    Sirf VISION_CHECK=on/auto + budget normal par ek call. Fail ho to
    pure scoring hi kaafi hai; ye kabhi render ko block nahi karta,
    sirf zyada irrelevant frames par public -> private kar sakta hai.
    """
    mode = ENV.get("VISION_CHECK", "auto").lower()
    if mode == "off" or not GEMINI_KEY:
        return []
    if mode == "auto" and strategy.budget_plan()["mode"] != "normal":
        return []
    try:
        import base64
        total = duration(path)
        frames = []
        for n, at in enumerate((total * 0.15, total * 0.5, total * 0.85)):
            frame = f"work/vision_{n}.jpg"
            run("-ss", f"{at:.1f}", "-i", path, "-frames:v", "1",
                "-vf", "scale=640:-1", frame)
            with open(frame, "rb") as f:
                frames.append(base64.b64encode(f.read()).decode())
        strategy.record_usage("gemini_calls", 1)
        parts = [{"text": "These are 3 frames from a mystery documentary. "
                          "For each frame say if the visual looks generic/"
                          "irrelevant stock filler or relevant to a "
                          "documentary scene. Return JSON: "
                          '{"frames":[{"relevant":true,"note":"..."}]}'}]
        parts += [{"inline_data": {"mime_type": "image/jpeg", "data": d}}
                  for d in frames]
        model = gemini_models()[0]
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent",
            headers={"x-goog-api-key": GEMINI_KEY},
            json={"contents": [{"parts": parts}],
                  "generationConfig": {"responseMimeType":
                                       "application/json"}},
            timeout=120)
        r.raise_for_status()
        out = json.loads(r.json()["candidates"][0]["content"]
                         ["parts"][0]["text"])
        bad = [f for f in out.get("frames", []) if not f.get("relevant")]
        print(f"   vision check: {len(bad)}/3 frames flagged irrelevant")
        return bad
    except Exception as e:
        print(f"[WARN] Vision check skipped: {type(e).__name__}")
        return []

def make_clip(spec, idx, out_path, used_clips=None):
    """Ek vertical Short render karo (clip part ya standalone spec)."""
    global W, H
    long_size, (W, H) = (W, H), (1080, 1920)
    try:
        words = voice(spec["script"], idx)
        length = duration(f"work/v{idx}.wav")
        photo, meta = visuals.archive_photo_with_meta(spec.get("photo")) \
            if spec.get("photo") else (None, None)
        if photo:
            if meta:
                asset_manifest.add_asset(ASSETS, **meta)
            visuals.photo_scene(run, idx, photo, length, W, H, zoom_in=True)
        else:
            scene_video(idx, spec["keyword"], length,
                        used_clips if used_clips is not None else set(),
                        narration=spec.get("script", ""),
                        heading=spec.get("hook", ""),
                        photo_query=spec.get("photo", ""))
        subtitles(words, hook=spec.get("hook"))
        bed = music_bed(length, MOOD)
        inputs = ["-i", f"work/s{idx}.mp4", "-i", f"work/v{idx}.wav"]
        graph = ("[0:v]" + fxmotion.grade_filter(
            vertical=True, captions_path=captions_filter()) + "[v];")
        if bed:
            inputs += ["-stream_loop", "-1", "-i", bed]
            graph += audio_mix_graph()
        else:
            graph += voice_only_graph()
        try:
            run(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
                "-t", f"{length:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "22", "-c:a", "aac", "-b:a", "192k", out_path)
        except Exception:
            run("-i", f"work/s{idx}.mp4", "-i", f"work/v{idx}.wav",
                "-vf", fxmotion.grade_filter(
                    vertical=True, captions_path=captions_filter()),
                "-map", "0:v", "-map", "1:a", "-t", f"{length:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                "-c:a", "aac", "-b:a", "192k", out_path)
        gate = validate_short_file(out_path)
        if not gate["ok"]:
            raise SystemExit(
                f"Shorts gate failed for {out_path}: {gate['issues']} "
                f"({gate['fix']}); not uploading a non-Short")
        return out_path
    finally:
        W, H = long_size


def make_short(pack):
    spec = {"script": pack["short_script"], "keyword": pack["short_keyword"],
            "hook": pack.get("thumb_text"), "photo": ""}
    return make_clip(spec, "short", "short.mp4")


def upload_clip(yt, spec, pack, long_id, path):
    gate = validate_short_file(path)
    if not gate["ok"]:
        raise SystemExit(f"Shorts gate failed: {gate['issues']}")
    body = {
        "snippet": {"title": spec["title"], "categoryId": "28",
                    "tags": trends.recommend_tags(
                        pack.get("tags", []),
                        trend_brief().get("top_tags", []),
                        topic=pack.get("topic", ""),
                        title=spec.get("title", ""), niche=NICHE,
                        max_tags=10, max_chars=300),
                    "description": seo.clip_description(spec, pack, long_id)},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    media = MediaFileUpload(path, mimetype="video/mp4", resumable=True)
    res = yt.videos().insert(part="snippet,status", body=body,
                             media_body=media).execute(num_retries=5)
    print(f"[OK] Clip part {spec['part']}/{spec['total']} uploaded "
          f"({PRIVACY}): https://youtu.be/{res['id']}")
    registry.record_topic(pack["topic"], res["id"], kind="clip_part",
                          extra={"trend": trends.snapshot(
                              trend_brief(), pack.get("tags", []),
                              spec.get("title", ""))})
    return res["id"]


def upload_short(yt, pack, long_id):
    spec = {"part": 1, "total": 1,
            "title": quality.shorts_title(pack["short_title"])}
    return upload_clip(yt, spec, pack, long_id, "short.mp4")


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
        asset_manifest.add_asset(ASSETS, "thumbnail", "Pollinations AI image",
                                 "ai-generated", identifier=keyword)
        return print("   thumbnail: AI image")
    except Exception as e:
        print(f"[WARN] AI image failed: {type(e).__name__}")
    try:  # 2) real photo
        r = requests.get("https://pixabay.com/api/", timeout=30, params={
            "key": PIXABAY_KEY, "q": keyword[:100], "image_type": "photo",
            "orientation": "horizontal", "safesearch": "true"})
        hit = r.json()["hits"][0]
        save(hit["largeImageURL"])
        asset_manifest.add_asset(ASSETS, "thumbnail", "Pixabay",
                                 "Pixabay Content License",
                                 identifier=hit.get("id", ""),
                                 url=hit.get("pageURL", ""))
        return print("   thumbnail: Pixabay photo")
    except Exception as e:
        print(f"[WARN] Photo failed: {type(e).__name__}")
    run("-ss", "3", "-i", "work/video.mp4", "-frames:v", "1", "work/bg.jpg")
    asset_manifest.add_asset(ASSETS, "thumbnail", "own video frame",
                             "procedural", identifier="video.mp4 frame")


THUMB_STYLES = (
    {"accent": (200, 10, 10), "first": (255, 225, 0), "shade": 235, "wrap": 10},
    {"accent": (0, 90, 200), "first": (255, 255, 255), "shade": 210, "wrap": 12},
    {"accent": (255, 140, 0), "first": (255, 225, 0), "shade": 255, "wrap": 8},
)


def _thumb_variant(base, text, style):
    img = base.copy()
    shade = Image.linear_gradient("L").rotate(-90).resize((900, 720))
    img.paste((0, 0, 0), (0, 0), ImageChops.multiply(
        shade, Image.new("L", shade.size, style["shade"])))
    draw = ImageDraw.Draw(img)
    lines = textwrap.wrap(text.upper(), style["wrap"])[:3] or ["MYSTERY"]
    size = 170
    while size > 60 and max(
            draw.textlength(x, ImageFont.truetype(FONT, size))
            for x in lines) > 700:
        size -= 6
    font = ImageFont.truetype(FONT, size)
    step = int(size * 1.18)
    y = (720 - step * len(lines)) // 2
    text_area = 0
    for n, line in enumerate(lines):
        width = draw.textlength(line, font)
        text_area += width * size
        if n == len(lines) - 1:  # aakhri line accent box mein
            draw.rectangle((40, y + 4, 80 + width, y + step - 2),
                           fill=style["accent"])
        draw.text((60, y), line, font=font, stroke_width=7,
                  stroke_fill="black",
                  fill=style["first"] if n == 0 else "white")
        y += step
    grey = img.convert("L")
    stat = ImageStat.Stat(grey)
    metrics = {"contrast": stat.stddev[0], "brightness": stat.mean[0],
               "text_coverage": text_area / (1280 * 720),
               "text_height_ratio": size / 720}
    return img, metrics


def thumbnail(text, prompt, keyword="mystery"):
    """3 variants banao, measurable score se best chuno, baqi audit ke liye."""
    thumbnail_background(prompt, keyword)
    base = ImageOps.fit(Image.open("work/bg.jpg").convert("RGB"), (1280, 720))
    base = ImageEnhance.Color(
        ImageEnhance.Contrast(base).enhance(1.25)).enhance(1.3)
    base = ImageEnhance.Sharpness(base).enhance(1.6)
    variants = []
    for n, style in enumerate(THUMB_STYLES, 1):
        img, metrics = _thumb_variant(base, text, style)
        path = f"work/thumb_{n}.jpg"
        img.save(path, quality=92)
        variants.append({"path": path, "metrics": metrics,
                         "score": quality.score_thumbnail_metrics(metrics)})
    best = quality.choose_thumbnail_variant(variants)
    Image.open(best["path"]).save("thumbnail.jpg", quality=92)
    print(f"   thumbnail variants: {[v['score'] for v in variants]} "
          f"-> {best['path']}")
    return variants


# ---------- 7. Upload ----------
def yt_client():
    creds = Credentials(None, refresh_token=ENV["YT_REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=ENV["YT_CLIENT_ID"], client_secret=ENV["YT_CLIENT_SECRET"])
    return build("youtube", "v3", credentials=creds)


def upload(pack):
    yt = yt_client()
    tags, size = [], 0
    for t in pack["tags"]:
        t = t.replace("<", "").replace(">", "").strip()
        if t and size + len(t) + 3 <= 450:
            tags.append(t)
            size += len(t) + 3
    credits = asset_manifest.credits_summary(ASSETS)
    body = {
        "snippet": {"title": quality.clean_title(pack["title"], 100), "tags": tags, "categoryId": "28",
                    "description": seo.build_description(pack, credits=credits)},
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    media = MediaFileUpload("final.mp4", mimetype="video/mp4", chunksize=8 << 20, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk(num_retries=5)
    print(f"[OK] Uploaded ({PRIVACY}): https://youtu.be/{response['id']}")
    registry.record_topic(pack["topic"], response["id"], kind="long",
                          extra={"trend": trends.snapshot(
                              trend_brief(), tags, pack.get("title", ""))})
    topics = history()
    with open(HISTORY, "w", encoding="utf-8") as f:  # legacy file bhi fresh rakho
        json.dump(topics, f, indent=2)
    try:  # API pin nahi kar sakti: text state mein save, owner Studio se pin kare
        pinned = seo.pinned_comment(pack)
        with open("work/pinned_comment.txt", "w", encoding="utf-8") as f:
            f.write(pinned + "\n")
        rows = []
        if os.path.exists("pinned_comments.json"):
            with open("pinned_comments.json", encoding="utf-8") as f:
                rows = json.load(f)
        rows.append({"video_id": response["id"], "text": pinned,
                     "date": dt.datetime.now(dt.timezone.utc).isoformat()})
        with open("pinned_comments.json", "w", encoding="utf-8") as f:
            json.dump(rows[-100:], f, indent=1, ensure_ascii=False)
    except Exception as e:
        print(f"[WARN] Pinned comment save failed: {type(e).__name__}")
    try:
        brain.record(response["id"], pack["topic"], PLAN)
    except Exception as e:
        print(f"[WARN] Brain record failed: {type(e).__name__}")
    try:
        yt.thumbnails().set(videoId=response["id"], media_body=MediaFileUpload("thumbnail.jpg")).execute()
    except Exception as e:
        print(f"[WARN] Thumbnail failed (channel phone verify karein): {e}")
    return yt, response["id"]


def main():
    global PRIVACY, ASSETS
    os.makedirs("work", exist_ok=True)
    ASSETS = asset_manifest.new_manifest()
    print("1) Script + SEO", flush=True)
    pack = gemini_pack()
    score, issues = quality.score_package(pack, history())
    decision = quality.gate_decision(score, issues, QUALITY_GATE,
                                     QUALITY_MIN_SCORE)
    print(f"   quality gate: score {score}/100, issues {issues} -> {decision}")
    blockers = viral.viral_blockers(pack, trend_brief())
    print(f"   viral blockers: score {blockers['score']}/100, "
          f"impression proxy {blockers['impression_proxy']['score']}/100 "
          f"{blockers['impression_proxy']['reasons']}")
    for blocker in blockers["blockers"]:
        print(f"   [{blocker['severity']}] {blocker['message']}")
    strat = pack.get("_strategy") or {}
    min_strategy = float(ENV.get("STRATEGY_MIN_SCORE", "30"))
    if strat and strat.get("total", 100) < min_strategy and decision == "public":
        print(f"[WARN] Strategy score {strat['total']} < {min_strategy}: "
              "uploading PRIVATE (weak earning/audience fit)")
        decision = "private"
    if ENV.get("DEMAND_CHECK", "on").lower() not in ("0", "off", "no"):
        try:
            results = demand.fetch_search_results(
                ENV["YOUTUBE_API_KEY"], pack.get("topic", ""))
            d = demand.score_demand(pack.get("topic", ""),
                                    pack.get("title", ""), results)
            print(f"   demand check: score {d['score']}/100 "
                  f"saturated={d['saturated']} {d['reasons']}")
            pack["_demand"] = d
            if d["saturated"] and decision == "public":
                print("[WARN] Topic saturated hai, uploading PRIVATE "
                      "(views ka mauqa kam hai)")
                decision = "private"
        except Exception as e:
            print(f"[WARN] Demand check skipped: {type(e).__name__}")
    if decision == "skip":
        raise SystemExit("Quality gate: weak/duplicate pack skipped, "
                         "nothing uploaded.")
    if decision == "private" and PRIVACY == "public":
        print("[WARN] Quality gate: uploading PRIVATE instead of public")
        PRIVACY = "private"
    ASSETS["topic"] = pack.get("topic", "")
    print("2) Voice, footage, render", flush=True)
    render(pack["scenes"], hook=pack.get("hook") or pack.get("thumb_text"),
           mood_name=pack.get("_mood") or MOOD)
    print("3) Thumbnail", flush=True)
    thumbnail(pack["thumb_text"], pack["thumb_prompt"], pack.get("thumb_keyword", "mystery"))
    asset_manifest.save_manifest(ASSETS)
    if not asset_manifest.manifest_ok(ASSETS):
        print("[WARN] Asset manifest mein unknown-licence asset hai: "
              "work/assets.json check karein")
    if len(vision_blocker_check()) >= 2 and PRIVACY == "public":
        print("[WARN] Vision check: 2+ irrelevant frames, "
              "uploading PRIVATE instead of public")
        PRIVACY = "private"
    budget = strategy.budget_plan(clips_per_long=clips.clips_per_long())
    parts = clips.derive_clip_parts(pack, budget["clips_per_long"])
    print(f"   clip parts: {len(parts)} "
          f"(CLIPS_PER_LONG={clips.clips_per_long()})")
    if ENV.get("DRY_RUN", "").lower() in ("1", "true", "yes"):
        used_clips = set()
        for spec in parts:  # dry-run mein parts render, upload nahi
            make_clip(spec, f"clip{spec['part']}",
                      f"work/clip_part_{spec['part']}.mp4",
                      used_clips=used_clips)
        asset_manifest.save_manifest(ASSETS)
        print("[OK] Dry run: final.mp4 + thumbnail.jpg + "
              f"{len(parts)} clip parts ready, no upload")
        return
    print("4) Upload", flush=True)
    try:
        yt, video_id = upload(pack)
        uploads.record_status("long", "uploaded", detail=video_id)
    except Exception as e:
        error_class = uploads.classify_error(e)
        print(f"[WARN] Long upload failed ({error_class}): {e}")
        print(f"   Next step: {uploads.NEXT_STEPS[error_class]}")
        uploads.record_status("long", "failed", error_class, str(e))
        if not uploads.should_try_shorts(error_class):
            asset_manifest.save_manifest(ASSETS)
            uploads.cleanup_tracked({"used_topics.json", "brain.json"})
            return
        print("5) Long ruk gayi, standalone Shorts try kar rahe hain",
              flush=True)
        yt = yt_client()
        video_id = ""
    print("5) Clip parts (Shorts)", flush=True)
    used_clips = set()
    for spec in parts:  # ek part fail ho to baqi + long run kamyab rahe
        try:
            path = make_clip(spec, f"clip{spec['part']}",
                             f"work/clip_part_{spec['part']}.mp4",
                             used_clips=used_clips)
            upload_clip(yt, spec, pack, video_id, path)
        except (Exception, SystemExit) as e:
            print(f"[WARN] Clip part {spec['part']} failed: "
                  f"{type(e).__name__}: {e}")
    asset_manifest.save_manifest(ASSETS)
    uploads.cleanup_tracked({"used_topics.json", "brain.json"})


if __name__ == "__main__":
    main()
