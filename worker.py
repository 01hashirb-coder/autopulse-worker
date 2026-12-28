import os
import json
import asyncio
import requests
import subprocess
import edge_tts
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Config from GitHub Secrets (fallback to empty strings)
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
        f"?part=snippet&type=video&order=viewCount&maxResults=5"
        f"&q={requests.utils.quote(NICHE_QUERY)}&key={YOUTUBE_API_KEY}"
    )
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        return "Top AI Automation Tools 2026"
    return items[0]["snippet"]["title"]

def generate_pack_with_gemini(reference_title):
    prompt = f"""You are a YouTube automation director creating 100% ORIGINAL, copyright-free content inspired by: "{reference_title}".
Return ONLY valid JSON with these exact keys:
{{
  "title": "High-CTR YouTube Shorts title under 70 chars",
  "description": "Engaging 2-paragraph SEO description",
  "tags": ["ai", "automation", "tech", "shorts"],
  "pixabay_query": "2 word visual search query like artificial intelligence or technology",
  "script": "A punchy 45-second spoken script with no stage directions or brackets."
}}"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
    r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
    try:
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        cleaned = raw.replace("```json", "").replace("```", "").strip()
        return json.loads(cleaned)
    except Exception:
        return {
            "title": f"{reference_title[:48]} - Quick Guide",
            "description": f"Original AI & automation breakdown inspired by {reference_title}.",
            "tags": ["ai", "automation", "tech", "shorts"],
            "pixabay_query": "technology",
            "script": "Most creators are still doing everything manually. Today, free AI tools can scan trends, write scripts, and organize your workflow in seconds. Follow AutoPulse for daily automation tips."
        }

def download_pixabay_video(query, out_path="bg.mp4"):
    url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={requests.utils.quote(query)}&per_page=3"
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    hits = r.json().get("hits", [])
    if not hits:
        r = requests.get(f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q=technology&per_page=3", timeout=20)
        hits = r.json().get("hits", [])
    video_url = hits[0]["videos"]["medium"]["url"]
    vr = requests.get(video_url, stream=True, timeout=60)
    with open(out_path, "wb") as f:
        for chunk in vr.iter_content(chunk_size=1024 * 256):
            if chunk:
                f.write(chunk)
    return out_path

async def generate_voiceover(text, out_path="voice.mp3"):
    communicate = edge_tts.Communicate(text, "en-US-ChristopherNeural")
    await communicate.save(out_path)
    return out_path

def render_video(bg_path="bg.mp4", audio_path="voice.mp3", out_path="output.mp4"):
    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", bg_path,
        "-i", audio_path,
        "-shortest",
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
        "-c:a", "aac", "-b:a", "128k",
        out_path
    ]
    subprocess.run(cmd, check=True)
    return out_path

def upload_to_youtube(video_path, title, description, tags):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        print("Skipping YouTube upload: OAuth secrets not set yet.")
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
            "privacyStatus": "public"
        }
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = req.execute()
    print("Uploaded successfully! Video ID:", resp.get("id"))
    return resp.get("id")

def main():
    print("1. Scanning YouTube trends...")
    ref_title = get_trending_topic()
    print("Reference:", ref_title)

    print("2. Generating original copyright-free pack with Gemini...")
    pack = generate_pack_with_gemini(ref_title)
    print("Title:", pack["title"])

    print("3. Downloading royalty-free stock video from Pixabay...")
    download_pixabay_video(pack.get("pixabay_query", "technology"))

    print("4. Generating free AI voiceover with Edge-TTS...")
    asyncio.run(generate_voiceover(pack["script"]))

    print("5. Rendering final 9:16 video with FFmpeg...")
    render_video()

    print("6. Uploading to YouTube...")
    upload_to_youtube("output.mp4", pack["title"], pack["description"], pack.get("tags", []))
    print("AutoPulse cycle complete!")

if __name__ == "__main__":
    main()
