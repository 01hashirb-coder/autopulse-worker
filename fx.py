"""Shorts ki editing: highlight captions, hook text, archive photos, zoom."""
import io
import requests
from PIL import Image, ImageFilter, ImageOps
import worker

W, H, FPS = 1080, 1920, 30
BANNED = ("you won't believe", "what happened next", "little did", "dive into", "delve", "buckle up",
          "shocking truth", "will blow your mind", "in this video", "have you ever wondered",
          "shrouded in mystery", "chilling tale", "to this day", "stay tuned", "like and subscribe")
AGENT = {"User-Agent": "AutoPulse/1.0 (https://github.com/01hashirb-coder/autopulse-worker)"}


def archive_photo(query):
    """Wikimedia Commons se sirf public domain / CC0 tasveer."""
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=AGENT, timeout=30, params={
            "action": "query", "format": "json", "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
            "gsrnamespace": 6, "gsrlimit": 10, "prop": "imageinfo", "iiprop": "url|extmetadata|size",
            "iiurlwidth": 1600})
        pages = r.json().get("query", {}).get("pages", {}).values()
        for page in sorted(pages, key=lambda p: p["index"]):
            info = page["imageinfo"][0]
            licence = info["extmetadata"].get("LicenseShortName", {}).get("value", "").lower()
            if not (licence.startswith("public domain") or licence.startswith("cc0")) or info["width"] < 600:
                continue
            data = requests.get(info["thumburl"], headers=AGENT, timeout=60)
            data.raise_for_status()
            return Image.open(io.BytesIO(data.content)).convert("RGB")
    except Exception as e:
        print(f"[WARN] Archive photo: {type(e).__name__}")
    return None


def photo_scene(idx, photo, seconds, zoom_in):
    """Poori photo (crop ke baghair) dhundle background par, ahista zoom."""
    size = (W * 2, H * 2)
    frame = ImageOps.fit(photo, size).filter(ImageFilter.GaussianBlur(40)).point(lambda p: int(p * 0.4))
    front = ImageOps.contain(photo, (int(size[0] * 0.94), int(size[1] * 0.7)))
    frame.paste(front, ((size[0] - front.width) // 2, (size[1] - front.height) // 2))
    frame.save(f"work/i{idx}.png")
    n = max(round(seconds * FPS), 1)
    z = f"1+0.12*on/{n}" if zoom_in else f"1.12-0.12*on/{n}"
    worker.run("-i", f"work/i{idx}.png", "-vf",
               f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS},"
               "setsar=1,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
               f"work/s{idx}.mp4")


def safe(text):
    return text.replace("{", "").replace("}", "").replace("\\", "").upper()


def captions(words, hook):
    """3 lafz ek saath; bola jane wala lafz peela aur bara. Shuru mein hook."""
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: C,DejaVu Sans,82,&H00FFFFFF,&H00000000,&H80000000,-1,1,7,3,2,90,90,520
Style: K,DejaVu Sans,96,&H00FFFFFF,&H000A0AC8,&H00000000,-1,3,18,0,8,90,90,260

[Events]
Format: Layer, Start, End, Style, Text
"""
    lines = [f"Dialogue: 1,{worker.ts(0)},{worker.ts(2.5)},K,"
             f"{{\\fscx70\\fscy70\\t(0,180,\\fscx100\\fscy100)\\fad(0,200)}}{safe(hook)}"]
    for i in range(0, len(words), 3):
        group = words[i:i + 3]
        nxt = words[i + 3][1] if i + 3 < len(words) else group[-1][2] + 0.3
        for j, (_, start, _end) in enumerate(group):
            stop = group[j + 1][1] if j + 1 < len(group) else min(nxt, group[-1][2] + 0.3)
            text = " ".join(
                f"{{\\c&H00E5FF&\\fscx112\\fscy112}}{safe(w[0])}{{\\r}}" if k == j else safe(w[0])
                for k, w in enumerate(group))
            lines.append(f"Dialogue: 0,{worker.ts(start)},{worker.ts(stop)},C,{text}")
    with open("work/subs.ass", "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines) + "\n")
