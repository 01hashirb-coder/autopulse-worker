import os
import json
import asyncio
import random
import requests
import subprocess
import edge_tts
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
        f"?part=snippet&type=video&order=viewCount&maxResults=10"
        f"&q={requests.utils.quote(NICHE_QUERY)}&key={YOUTUBE_API_KEY}"
    )
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        return "Top AI Automation Tools 2026"
    return random.choice(items)["snippet"]["title"]


def generate_pack_with_gemini(reference_title):
    prompt = f"""You are a senior YouTube scriptwriter creating a 100% ORIGINAL, high-retention 16:9 LONG-FORM YouTube video inspired by: "{reference_title}".
Return ONLY valid JSON with these exact keys:
{{
  "title": "High-CTR YouTube video title under 70 chars (no hashtags)",
  "description": "Detailed 3-paragraph SEO description with call to action",
  "tags": ["ai", "automation", "tech", "productivity", "tutorial"],
  "visual_queries": [
    "artificial intelligence",
    "computer coding",
    "futuristic technology",
    "digital workflow",
    "modern workspace"
  ],
  "script": "Write an engaging 350 to 420 word spoken script (about 2.5 minutes long). Start with a strong hook, explain 3 clear practical points, and end with a natural subscribe call to action. Plain spoken English only, NO stage directions, NO brackets, NO markdown."
}}"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
    r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=40)
    try:
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        cleaned = raw.replace("```json", "").replace("```", "").strip()
        return json.loads(cleaned)
    except Exception:
        return {
            "title": f"{reference_title[:48]} - Complete Guide",
            "description": f"In-depth breakdown and practical tips inspired by {reference_title}. Subscribe for more AI & automation guides.",
            "tags": ["ai", "automation", "tech", "productivity"],
            "visual_queries": ["technology", "computer", "coding", "office", "abstract digital"],
            "script": (
                "Most people are still wasting hours every single day doing repetitive digital work manually. "
                "In this video, we break down how modern AI automation tools can handle research, scripting, and workflow management for you automatically. "
                "First, identify the tasks you repeat daily like drafting emails, summarizing notes, or organizing data. "
                "Second, connect free AI assistants and cloud workers so those tasks trigger on a schedule without you even opening your laptop. "
                "Third, always review your output quality and refine your prompts so every result looks crisp and professional. "
                "When you combine these three steps, you save dozens of hours every week and focus only on high-value creative decisions. "
                "If you found this helpful, hit like and subscribe to AutoPulse for more practical automation breakdowns."
            )
        }


def download_pixabay_clips(queries, max_clips=5):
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
                subprocess.run([
                    "ffmpeg", "-y", "-i", out_file,
                    "-t", "12",
                    "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,format=yuv420p",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                    norm_file
                ], check=True)
                clips.append(norm_file)
                break
        except Exception as e:
            print(f"Skipping clip for '{q}':", e)
    if not clips:
        raise RuntimeError("No Pixabay clips could be downloaded.")
    return clips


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
    print(f"Target video duration
