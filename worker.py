import os
import json
import asyncio
import random
import textwrap
import requests
import subprocess
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
YT_CLIENT_ID = os.environ.get("YT_CLIENT_ID", "")
YT_CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "")
YT_REFRESH_TOKEN = os.environ.get("YT_REFRESH_TOKEN", "")
NICHE_QUERY = os.environ.get("NICHE_QUERY", "AI automation tools")


def get_trending_topic():
    url = (
        f"https://www.googleapis.com/youtube/v3/search"
        f"?part=snippet&type=video&order=viewCount&maxResults=15"
        f"&q={requests.utils.quote(NICHE_QUERY)}&key={YOUTUBE_API_KEY}"
    )
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        return "Top AI Automation Tools 2026"
    return random.choice(items)["snippet"]["title"]


def generate_pack_with_gemini(reference_title):
    prompt = f"""You are a senior YouTube scriptwriter and SEO expert creating a 100% ORIGINAL, high-retention 16:9 LONG-FORM YouTube video inspired by: "{reference_title}".
Return ONLY valid JSON with these exact keys:
{{
  "title": "High-CTR YouTube video title under 68 chars",
  "thumbnail_text": "SHORT PUNCHY 3-4 WORDS IN CAPS",
  "description": "Detailed 3-paragraph SEO-rich YouTube description explaining what viewers will learn, key takeaways, and a subscribe call to action. End with 5 relevant hashtags.",
  "tags": ["ai automation", "artificial intelligence", "ai tools 2026", "productivity", "automation tutorial", "tech guide", "workflow automation", "make money with ai", "future of tech", "digital tools", "free ai tools", "smart workflow", "autopulse", "ai tips"],
  "visual_queries": [
    "artificial intelligence",
    "computer coding",
    "futuristic technology",
    "digital workflow",
    "modern workspace",
    "data network",
    "robot technology",
    "software developer"
  ],
  "script": "Write an engaging 420 to 500 word spoken script (about 3 minutes long). Start with a strong hook, explain 4 clear practical points with real examples, and end with a natural subscribe call to action. Plain spoken English only, NO stage directions, NO brackets, NO markdown."
}}"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
    r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=45)
    try:
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        cleaned = raw.replace("```json", "").replace("```", "").strip()
        return json.loads(cleaned)
    except Exception:
        return {
            "title": f"{reference_title[:45]} - Complete Guide",
            "thumbnail_text": "MASTER AI NOW",
            "description": (
                f"In this complete breakdown, we explore practical strategies inspired by {reference_title}.\n\n"
                "You will learn how to automate repetitive tasks, boost productivity, and use free modern tools to save hours every single day.\n\n"
                "Like, share, and subscribe for more practical tech and AI automation breakdowns!\n\n"
                "#AI #Automation #Productivity #Tech #Tutorial"
            ),
            "tags": ["ai automation", "artificial intelligence", "ai tools", "productivity", "tech tutorial", "workflow", "free ai tools", "future tech", "digital tools", "smart work", "ai guide", "autopulse"],
            "visual_queries": ["technology", "computer", "coding", "office", "abstract digital", "server room", "circuit board", "workspace"],
            "script": (
                "Most people are still wasting hours every single day doing repetitive digital work manually. "
                "In this video, we break down how modern AI automation tools can handle research, scripting, and workflow management for you automatically. "
                "First, identify the tasks you repeat daily like drafting emails, summarizing notes, or organizing data. "
                "Second, connect free AI assistants and cloud workers so those tasks trigger on a schedule without you even opening your laptop. "
                "Third, always review your output quality and refine your prompts so every result looks crisp and professional. "
                "Fourth, track what saves you the most time and double down on those exact workflows every week. "
                "When you combine these four steps, you save dozens of hours and focus only on high-value creative decisions. "
                "If you found this helpful, hit like and subscribe to AutoPulse for more practical automation breakdowns."
            )
        }


def download_pixabay_clips(queries, max_clips=8):
    clips = []
    seen_urls = set()
    for i, q in enumerate(queries[:max_clips]):
        try:
            url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={requests.utils.quote(q)}&video_type=film&per_page=5"
            r = requests.get(url, timeout=20)
            hits = r.json().get("hits", [])
            if not hits:
                r = requests.get(f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q=technology&per_page=5", timeout=20)
                hits = r.json().get("hits", [])
            for hit in hits:
                vid = hit["videos"].get("large") or hit["videos"].get("medium")
                if not vid:
                    continue
                vurl = vid["url"]
                if vurl in seen_urls:
                    continue
                seen_urls.add(vurl)
                out_file = f"clip_{i}.mp4"
                vr = requests.get(vurl, stream=True, timeout=60)
                with open(out_file, "wb") as f:
                    for chunk in vr.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
                norm_file = f"norm_{i}.mp4"
                vf = (
                    "scale=1920:1080:force_original_aspect_ratio=increase,"
                    "crop=1920:1080,fps=30,"
                    "zoompan=z='min(zoom+0.0005,1.08)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080,"
                    "fade=t=in:st=0:d=0.4,fade=t=out:st=8.6:d=0.4,format=yuv420p"
                )
                subprocess.run([
                    "ffmpeg", "-y", "-i", out_file,
                    "-t", "9",
                    "-vf", vf,
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    norm_file
                ], check=True)
                clips.append(norm_file)
                break
        except Exception as e:
            print(f"Skipping clip for '{q}':", e)
    if not clips:
        raise RuntimeError("No Pixabay clips could be downloaded.")
    return clips


def create_thumbnail(first_clip_path, thumb_text, out_path="thumbnail.jpg"):
    frame_path = "bg_frame.jpg"
    subprocess.run([
        "ffmpeg", "-y", "-i", first_clip_path, "-ss", "00:00:02",
        "-vframes", "1", frame_path
    ], check=True)

    img = Image.open(frame_path).convert("RGBA").resize((1280, 720))
    overlay = Image.new("RGBA", img.size, (10, 14, 28, 140))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    font = None
    for fp in font_paths:
        if os.path.exists(fp):
            font = ImageFont.truetype(fp, 94)
            break
    if font is None:
        font = ImageFont.load_default()

    wrapped = textwrap.fill(thumb_text.upper(), width=14)
    bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, align="center")
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    x = (1280 - w) / 2
    y = (720 - h) / 2

    draw.rectangle([28, 28, 1252, 692], outline=(255, 200, 0, 230), width=12)
    draw.multiline_text((x + 6, y + 6), wrapped, font=font, fill=(0, 0, 0, 255), align="center")
    draw.multiline_text((x, y), wrapped, font=font, fill=(255, 255, 255, 255), align="center")

    img.convert("RGB").save(out_path, "JPEG", quality=92)
    return out_path


async def generate_voiceover_and_subs(text, audio_path="voice.mp3", srt_path="subs.srt"):
    communicate = edge_tts.Communicate(text, "en-US-ChristopherNeural", rate="+0%")
    submaker = edge_tts.SubMaker()
    with open(audio_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                submaker.feed(chunk)
    with open(srt_path, "w", encoding="utf-8") as srt_file:
        srt_file.write(submaker.get_srt())
    return audio_path, srt_path


def get_audio_duration(audio_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", audio_path
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def render_long_video(clips, audio_path="voice.mp3", srt_path="subs.srt", out_path="output.mp4"):
    audio_dur = get_audio_duration(audio_path)
    print(f"Target video duration: {audio_dur:.1f}s using {len(clips)} unique clips")

    concat_lines = []
    est_dur = 0.0
    idx = 0
    while est_dur < audio_dur + 9:
        concat_lines.append(f"file '{clips[idx % len(clips)]}'\n")
        est_dur += 9.0
        idx += 1

    with open("concat.txt", "w", encoding="utf-8") as f:
        f.writelines(concat_lines)

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt",
        "-c", "copy", "merged_bg.mp4"
    ], check=True)

    # First try burning subtitles if subs.srt is non-empty
    sub_style = "FontName=DejaVu Sans,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=45"
    has_subs = os.path.exists(srt_path) and os.path.getsize(srt_path) > 20

    if has_subs:
        try:
            subprocess.run([
                "ffmpeg", "-y",
                "-i", "merged_bg.mp4",
                "-i", audio_path,
                "-shortest",
                "-vf", f"subtitles={srt_path}:force_style='{sub_style}'",
                "-af", "loudnorm",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart",
                out_path
            ], check=True)
            return out_path
        except subprocess.CalledProcessError:
            print("Subtitle burn-in failed; falling back to clean 16:9 HD video without burned subs...")

    # Fallback: clean 16:9 Full HD video + normalized audio
    subprocess.run([
        "ffmpeg", "-y",
        "-i", "merged_bg.mp4",
        "-i", audio_path,
        "-shortest",
        "-af", "loudnorm",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        out_path
    ], check=True)
    return out_path


def upload_to_youtube(video_path, thumb_path, title, description, tags):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        print("Skipping YouTube upload: OAuth secrets not set.")
        return None
    creds = Credentials(
        None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "28"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = req.execute()
    video_id = resp.get("id")
    print("Uploaded successfully! Video ID:", video_id)

    if video_id and os.path.exists(thumb_path):
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")
            ).execute()
            print("Custom thumbnail uploaded successfully!")
        except Exception as e:
            print("Thumbnail upload skipped (check phone verification in YouTube Studio):", e)
    return video_id


def main():
    print("1. Scanning YouTube trends...")
    ref_title = get_trending_topic()
    print("Reference:", ref_title)

    print("2. Generating 16:9 long-form script, thumbnail text & full SEO pack...")
    pack = generate_pack_with_gemini(ref_title)
    print("Title:", pack["title"])

    print("3. Downloading 8 unique HD film clips with cinematic zoom & fade...")
    queries = pack.get("visual_queries", ["technology", "coding", "office", "digital", "ai", "server", "robot", "workspace"])
    clips = download_pixabay_clips(queries, max_clips=8)

    print("4. Creating custom 1280x720 YouTube thumbnail...")
    thumb_path = create_thumbnail(clips[0], pack.get("thumbnail_text", pack["title"][:22]))

    print("5. Generating voiceover + SRT subtitles with Edge-TTS...")
    asyncio.run(generate_voiceover_and_subs(pack["script"]))

    print("6. Rendering 16:9 Full HD multi-clip video with subtitles...")
    render_long_video(clips)

    print("7. Uploading video, SEO tags, description & custom thumbnail to YouTube...")
    upload_to_youtube("output.mp4", thumb_path, pack["title"], pack["description"], pack.get("tags", []))
    print("AutoPulse cycle complete!")


if __name__ == "__main__":
    main()
