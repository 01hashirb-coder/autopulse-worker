"""Archive photos for long-form and Shorts (public domain / CC0 only)."""
import io

import requests
from PIL import Image, ImageFilter, ImageOps

import assets as asset_manifest
import fxmotion

AGENT = {"User-Agent": "AutoPulse/2.0 (https://github.com/01hashirb-coder/autopulse-worker)"}


def archive_photo(query):
    """Wikimedia Commons se sirf public domain / CC0 tasveer, warna None."""
    photo, _meta = archive_photo_with_meta(query)
    return photo


def archive_photo_with_meta(query):
    """(image, meta) — sirf PD/CC0; unknown licence hamesha reject."""
    if not query:
        return None, None
    try:
        r = requests.get("https://commons.wikimedia.org/w/api.php",
                         headers=AGENT, timeout=30, params={
                             "action": "query", "format": "json",
                             "generator": "search",
                             "gsrsearch": f"{query} filetype:bitmap",
                             "gsrnamespace": 6, "gsrlimit": 10,
                             "prop": "imageinfo",
                             "iiprop": "url|extmetadata|size",
                             "iiurlwidth": 1600})
        pages = r.json().get("query", {}).get("pages", {}).values()
        for page in sorted(pages, key=lambda p: p["index"]):
            info = page["imageinfo"][0]
            licence = info["extmetadata"].get(
                "LicenseShortName", {}).get("value", "").strip()
            if not asset_manifest.is_allowed_licence(licence) \
                    or not (licence.lower().startswith("public domain")
                            or licence.lower().startswith("cc0")) \
                    or info["width"] < 600 or not info.get("thumburl"):
                continue  # unknown/other licence: copyright risk, skip
            data = requests.get(info["thumburl"], headers=AGENT, timeout=60)
            data.raise_for_status()
            meta = {"kind": "archive_photo", "source": "Wikimedia Commons",
                    "licence": licence, "id": str(page.get("title", "")),
                    "url": info.get("descriptionurl", "")}
            return Image.open(io.BytesIO(data.content)).convert("RGB"), meta
    except Exception as e:
        print(f"[WARN] Archive photo: {type(e).__name__}")
    return None, None


def photo_scene(run, idx, photo, seconds, width, height, zoom_in=True,
                fps=30, level=None):
    """Poori photo dhundle background par, ahista zoom. `run` = ffmpeg runner."""
    size = (width * 2, height * 2)
    frame = ImageOps.fit(photo, size).filter(
        ImageFilter.GaussianBlur(40)).point(lambda p: int(p * 0.4))
    front = ImageOps.contain(photo, (int(size[0] * 0.94), int(size[1] * 0.82)))
    frame.paste(front, ((size[0] - front.width) // 2,
                        (size[1] - front.height) // 2))
    path = f"work/i{idx}.png"
    frame.save(path)
    level = level or fxmotion.fx_level()
    filt = fxmotion.still_filter(width, height, seconds, level, zoom_in, fps)
    try:
        run("-i", path, "-vf", filt,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            f"work/s{idx}.mp4")
    except Exception:  # FX graph fail ho to plain still, render na ruke
        run("-i", path, "-vf",
            fxmotion.still_filter(width, height, seconds, "off", zoom_in, fps),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            f"work/s{idx}.mp4")
