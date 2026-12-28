import os
import json
import random
import asyncio
import textwrap
import subprocess
import urllib.parse
import requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
import edge_tts
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# ==========================================
# 1. ENVIRONMENT SECRETS (GitHub Secrets)
# ==========================================
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"]
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"]
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

USED_TOPICS_FILE = "used_topics.json"
MUSIC_DIR = "assets/music"
VOICE = "en-US-ChristopherNeural"  # Documentary style deep voice

# ==========================================
# 2. YOUTUBE AUTH
# ==========================================
def get_youtube_service():
    creds = Credentials(
        token=None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
        scopes=[
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube"
        ],
    )
    return build("youtube", "v3", credentials=creds)

# ==========================================
# 3. TOPIC TRACKING (Duplicate Guard)
# ==========================================
def load_used_topics():
    if os.path.exists(USED_TOPICS_FILE):
        with open(USED_TOPICS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_used_topic(topic):
    topics = load_used_topics()
    if topic not in topics:
        topics.append(topic)
        with open(USED_TOPICS_FILE, "w", encoding="utf-8") as f:
            json.dump(topics, f, indent=2)

# ==========================================
# 4. AI SCRIPT, SEO, TAGS & VISUAL KEYWORDS
# ==========================================
def generate_documentary_pack():
    used = load_used_topics()
    fallback_topics = [
        "The Hidden Economy of Abandoned Megacities",
        "How One Algorithm Changed Global Finance Forever",
        "The Dark Side of Deep Sea Internet Cables",
        "Why Ancient Roman Concrete Outlasts Modern Buildings",
        "Inside the Silent War for Microchip Supremacy"
    ]
    available = [t for t in fallback_topics if t not in used]
    chosen_topic = random.choice(available) if available else random.choice(fallback_topics)

    if GEMINI_API_KEY:
        prompt = f"""
        Create a complete YouTube mini-documentary package (around 4 minutes when spoken, ~550-650 words).
        Avoid these already used topics: {used[-15:]}
        Return ONLY valid JSON with these exact keys:
        {{
          "topic": "Catchy viral documentary topic",
          "title": "High-CTR YouTube Title under 85 characters",
          "badge": "2-word badge like DEEP DIVE or HIDDEN TRUTH",
          "script": "Full engaging narration script with a strong hook and smooth storytelling. No stage directions, only spoken words.",
          "keywords": ["6 to 10 concrete visual search terms for stock HD videos like 'server room dark', 'cargo ship ocean', 'city night drone'"],
          "thumbnail_prompt": "Dramatic cinematic photography prompt for thumbnail background, no text",
          "description": "300-word SEO description with hook, summary, and bullet highlights (no hashtags here)",
          "hashtags": ["#documentary", "#history", "#technology", "#explained", "#viral"],
          "tags": ["15 to 20 high-ranking SEO tags without # symbol"]
        }}
        """
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
        try:
            r = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=60
            )
            r.raise_for_status()
            raw_text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            raw_text = raw_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return json.loads(raw_text)
        except Exception as e:
            print(f"[WARNING] Gemini fallback triggered: {e}")

    return {
        "topic": chosen_topic,
        "title": f"{chosen_topic} | Mini Documentary",
        "badge": "DEEP DIVE",
        "script": (
            f"Have you ever wondered about {chosen_topic}? "
            "Behind the headlines, there is a story most people never hear. "
            "Over the past decade, engineers, economists, and researchers have uncovered patterns "
            "that reshape how we understand the modern world. Every small decision creates a ripple effect "
            "across global systems, connecting cities, technology, and human ambition in unexpected ways. "
            "Stay with us as we break down the real forces driving this phenomenon."
        ),
        "keywords": ["city night drone", "technology server room", "ocean waves aerial", "modern architecture", "typing laptop dark"],
        "thumbnail_prompt": f"Dramatic dark cinematic scene representing {chosen_topic}, moody lighting, 4k",
        "description": f"In this mini documentary, we explore {chosen_topic} and uncover the hidden facts behind it.\n\nSubscribe for more deep-dive documentaries.",
        "hashtags": ["#documentary", "#deepdive", "#explained", "#facts", "#trending"],
        "tags": ["mini documentary", "explained", "deep dive", "facts", "educational", chosen_topic.lower()]
    }

# ==========================================
# 5. VOICEOVER + WORD TIMINGS (edge-tts)
# ==========================================
async def build_voiceover_and_timings(text, audio_path="voice.mp3"):
    communicate = edge_tts.Communicate(text, VOICE)
    word_timings = []
    with open(audio_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000.0
                dur = chunk["duration"] / 10_000_000.0
                word_timings.append((chunk["text"], start, start + dur))
    return audio_path, word_timings

def get_media_duration(path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ]
    out = subprocess.check_output(cmd).decode().strip()
    return float(out)

# ==========================================
# 6. ANIMATED ASS SUBTITLES (Bold + Pop-in)
# ==========================================
def create_ass_subtitles(words_with_timing, output_ass="subtitles.ass", width=1920, height=1080):
    def fmt_time(seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = seconds % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,62,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,105,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    chunk_size = 4
    for i in range(0, len(words_with_timing), chunk_size):
        chunk = words_with_timing[i:i + chunk_size]
        if not chunk:
            continue
        start_t = fmt_time(chunk[0][1])
        end_t = fmt_time(chunk[-1][2])
        text = " ".join([w[0].upper() for w in chunk]).replace("{", "").replace("}", "")
        styled = r"{\fscx85\fscy85\t(0,110,\fscx100\fscy100)\c&H0000FFFF&}" + text
        lines.append(f"Dialogue: 0,{start_t},{end_t},Default,,0,0,0,,{styled}\n")

    with open(output_ass, "w", encoding="utf-8") as f:
        f.writelines(lines)
    return output_ass

# ==========================================
# 7. MULTI-SOURCE HD VIDEO CLIPS (No Photos)
# ==========================================
def download_stock_clips(keywords, target_count=10):
    clip_urls = []
    # 1. Pexels
    if PEXELS_API_KEY:
        headers = {"Authorization": PEXELS_API_KEY}
        for kw in keywords:
            if len(clip_urls) >= target_count:
                break
            try:
                r = requests.get(
                    "[https://api.pexels.com/videos/search](https://api.pexels.com/videos/search)",
                    headers=headers,
                    params={"query": kw, "orientation": "landscape", "per_page": 3},
                    timeout=30
                )
                for v in r.json().get("videos", []):
                    files = sorted(v.get("video_files", []), key=lambda x: x.get("width", 0), reverse=True)
                    hd = next((f for f in files if f.get("width", 0) <= 1920 and f.get("link")), None)
                    if hd:
                        clip_urls.append(hd["link"])
            except Exception as e:
                print(f"[Pexels skip] {kw}: {e}")

    # 2. Pixabay fallback/mix
    if PIXABAY_API_KEY and len(clip_urls) < target_count:
        for kw in keywords:
            if len(clip_urls) >= target_count:
                break
            try:
                r = requests.get(
                    "[https://pixabay.com/api/videos/](https://pixabay.com/api/videos/)",
                    params={"key": PIXABAY_API_KEY, "q": kw, "per_page": 3},
                    timeout=30
                )
                for h in r.json().get("hits", []):
                    link = h.get("videos", {}).get("medium", {}).get("url")
                    if link:
                        clip_urls.append(link)
            except Exception as e:
                print(f"[Pixabay skip] {kw}: {e}")

    local_clips = []
    os.makedirs("clips", exist_ok=True)
    for idx, url in enumerate(clip_urls[:target_count]):
        out = f"clips/clip_{idx:02d}.mp4"
        try:
            with requests.get(url, stream=True, timeout=60) as resp:
                resp.raise_for_status()
                with open(out, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=1024 * 256):
                        f.write(chunk)
            local_clips.append(out)
        except Exception as e:
            print(f"[Download skip] {idx}: {e}")
    return local_clips

# ==========================================
# 8. PRO FFMPEG RENDER (Grade + Progress + Badge + Music + ASS)
# ==========================================
def render_documentary(clips, audio_path, ass_path, badge_text="DEEP DIVE", output_path="final_video.mp4"):
    duration = get_media_duration(audio_path)
    if not clips:
        raise RuntimeError("No HD clips downloaded! Check PEXELS_API_KEY or PIXABAY_API_KEY.")

    # Normalize every clip to 1920x1080 @ 30fps and silent
    norm_clips = []
    for i, c in enumerate(clips):
        nc = f"clips/norm_{i:02d}.mp4"
        cmd = [
            "ffmpeg", "-y", "-i", c,
            "-t", "10",
            "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", nc
        ]
        if subprocess.run(cmd).returncode == 0:
            norm_clips.append(nc)

    # Repeat clips list until we cover full narration duration
    concat_file = "concat.txt"
    with open(concat_file, "w") as f:
        for _ in range(max(1, int(duration // (len(norm_clips) * 6)) + 2)):
            for nc in norm_clips:
                f.write(f"file '{os.path.abspath(nc)}'\n")

    # Join clips
    joined = "joined_raw.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_file,
        "-t", str(duration), "-c", "copy", joined
    ], check=True)

    # Visual overlays (Color grade + Vignette + Progress bar + Badge + ASS Subs)
    safe_badge = badge_text.upper().replace("'", "")[:18]
    vf_chain = (
        "eq=contrast=1.08:saturation=1.15:brightness=-0.03,vignette=PI/5,"
        f"drawbox=x=0:y=ih-10:w=iw*(t/{duration}):h=10:color=yellow@0.9:t=fill,"
        "drawbox=x=40:y=40:w=300:h=56:color=black@0.65:t=fill,"
        f"drawtext=text='{safe_badge}':fontcolor=yellow:fontsize=28:x=62:y=56,"
        f"ass={ass_path}"
    )

    # Check optional local music in assets/music/
    music_files = []
    if os.path.isdir(MUSIC_DIR):
        music_files = [os.path.join(MUSIC_DIR, f) for f in os.listdir(MUSIC_DIR) if f.endswith(".mp3")]

    if music_files:
        bg_music = random.choice(music_files)
        cmd = [
            "ffmpeg", "-y",
            "-i", joined,
            "-i", audio_path,
            "-stream_loop", "-1", "-i", bg_music,
            "-filter_complex",
            f"[0:v]{vf_chain}[v];[2:a]volume=0.12[bgm];[1:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[a]",
            "-map", "[v]", "-map", "[a]",
            "-t", str(duration),
            "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-c:a", "aac", "-b:a", "192k",
            output_path
        ]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-i", joined,
            "-i", audio_path,
            "-vf", vf_chain,
            "-map", "0:v:0", "-map", "1:a:0",
            "-t", str(duration),
            "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-c:a", "aac", "-b:a", "192k",
            output_path
        ]

    subprocess.run(cmd, check=True)
    return output_path

# ==========================================
# 9. AUTO HIGH-CTR THUMBNAIL (Pollinations + Pillow)
# ==========================================
def generate_thumbnail(title_text, image_prompt, output_path="thumbnail.jpg"):
    encoded = urllib.parse.quote(f"{image_prompt}, dramatic cinematic lighting, 4k, ultra detailed, no text")
    url = f"[https://image.pollinations.ai/prompt/](https://image.pollinations.ai/prompt/){encoded}?width=1280&height=720&nologo=true"
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    bg_path = "raw_thumb.jpg"
    with open(bg_path, "wb") as f:
        f.write(resp.content)

    img = Image.open(bg_path).convert("RGBA").resize((1280, 720))
    img = ImageEnhance.Contrast(img).enhance(1.25)

    # Dark left gradient for text readability
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    for x in range(860):
        alpha = int(210 * (1 - x / 860))
        draw_ov.line([(x, 0), (x, 720)], fill=(0, 0, 0, alpha))
    img = Image.alpha_composite(img, overlay).convert("RGB")

    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 82)
    except Exception:
        font = ImageFont.load_default()

    wrapped = textwrap.wrap(title_text.upper(), width=14)[:3]
    y = 180
    for idx, line in enumerate(wrapped):
        color = (255, 220, 0) if idx == 0 else (255, 255, 255)
        for dx, dy in [(-4, -4), (4, -4), (-4, 4), (4, 4), (0, 4), (0, -4), (4, 0), (-4, 0)]:
            draw.text((60 + dx, y + dy), line, font=font, fill=(0, 0, 0))
        draw.text((60, y), line, font=font, fill=color)
        y += 102

    draw.rectangle([0, 0, 1279, 719], outline=(255, 220, 0), width=12)
    img.save(output_path, "JPEG", quality=92)
    return output_path

# ==========================================
# 10. YOUTUBE UPLOAD (SEO + Hashtags + Tags + Thumbnail)
# ==========================================
def upload_to_youtube(youtube, video_path, thumb_path, title, description_body, tags_list, hashtags_list):
    hashtags_str = " ".join([h if h.startswith("#") else f"#{h}" for h in hashtags_list[:15]])
    full_description = f"{description_body.strip()}\n\n{'-' * 30}\n{hashtags_str}"

    clean_tags, total_len = [], 0
    for t in tags_list:
        t = t.strip()
        if t and total_len + len(t) + 1 <= 490:
            clean_tags.append(t)
            total_len += len(t) + 1

    body = {
        "snippet": {
            "title": title[:100],
            "description": full_description[:4950],
            "tags": clean_tags,
            "categoryId": "27"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    response = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    video_id = response["id"]
    print(f"[OK] Video uploaded: [https://youtu.be/](https://youtu.be/){video_id}")

    if thumb_path and os.path.exists(thumb_path):
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")
            ).execute()
            print(f"[OK] Thumbnail set successfully!")
        except Exception as e:
            print(f"[WARNING] Thumbnail upload failed (Check channel phone verification): {e}")

    return video_id

# ==========================================
# MAIN PIPELINE
# ==========================================
def main():
    print("1) Generating documentary topic & SEO pack...")
    pack = generate_documentary_pack()

    print("2) Generating voiceover & word timings...")
    audio_path, word_timings = asyncio.run(build_voiceover_and_timings(pack["script"], "voice.mp3"))

    print("3) Building animated ASS subtitles...")
    ass_path = create_ass_subtitles(word_timings, "subtitles.ass")

    print("4) Downloading HD stock video clips...")
    clips = download_stock_clips(pack["keywords"], target_count=10)

    print("5) Rendering documentary with pro effects...")
    final_video = render_documentary(clips, audio_path, ass_path, badge_text=pack.get("badge", "DEEP DIVE"))

    print("6) Generating high-CTR thumbnail...")
    thumb_path = generate_thumbnail(pack["title"], pack["thumbnail_prompt"], "thumbnail.jpg")

    print("7) Uploading video + SEO + tags + thumbnail to YouTube...")
    youtube = get_youtube_service()
    upload_to_youtube(
        youtube, final_video, thumb_path,
        pack["title"], pack["description"], pack["tags"], pack["hashtags"]
    )

    save_used_topic(pack["topic"])
    print("[DONE] AutoPulse documentary pipeline completed!")

if __name__ == "__main__":
    main()
