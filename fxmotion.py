"""FX / 3D-like motion filter builders (pure string functions, testable).

Levels: off | light | full (env FX_LEVEL, default light).
- light: parallax Ken Burns on stills, gentle push-in/pan on stock.
- full:  light + stronger motion + dip-to-black transitions per scene
         (duration-preserving, so audio sync never drifts).
Every caller keeps a plain-filter fallback if ffmpeg rejects a graph.
"""
import os

LEVELS = ("off", "light", "full")


def fx_level(env=None):
    env = os.environ if env is None else env
    level = str(env.get("FX_LEVEL", "light")).lower()
    return level if level in LEVELS else "light"


def plain_stock_filter(width, height, fps=30):
    return (f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},format=yuv420p")


def dip_fade(seconds, fade=0.25):
    """Dip-to-black in/out for one scene; preserves total duration."""
    seconds = max(float(seconds), 0.1)
    fade = min(fade, seconds / 3)
    return (f"fade=t=in:st=0:d={fade:.2f},"
            f"fade=t=out:st={max(seconds - fade, 0):.2f}:d={fade:.2f}")


def stock_filter(width, height, seconds=5.0, level="light", seed=0, fps=30):
    """Push-in + slow pan (parallax feel) on a stock clip."""
    if level == "off":
        return plain_stock_filter(width, height, fps)
    seconds = max(float(seconds), 0.5)
    zoom = 0.10 if level == "full" else 0.06   # extra scale over the clip
    base = 1.10 if level == "full" else 1.06   # headroom for the pan
    direction = 1 if seed % 2 == 0 else -1
    pan = "(in_w-out_w)*(t/DUR)" if direction > 0 else \
        "(in_w-out_w)*(1-t/DUR)"
    pan = pan.replace("DUR", f"{seconds:.2f}")
    filt = (
        f"scale=w='{int(width * base)}*(1+{zoom}*t/{seconds:.2f})':"
        f"h='{int(height * base)}*(1+{zoom}*t/{seconds:.2f})':eval=frame,"
        f"crop={width}:{height}:x='{pan}':y='(in_h-out_h)/2',"
        f"fps={fps},format=yuv420p")
    if level == "full":
        filt += "," + dip_fade(seconds)
    return filt


def still_filter(width, height, seconds, level="light", zoom_in=True, fps=30):
    """Ken Burns zoom + horizontal parallax pan on a still image."""
    frames = max(round(float(seconds) * fps), 1)
    if level == "off":
        return (f"zoompan=z='1':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d={frames}:s={width}x{height}:fps={fps},"
                "setsar=1,format=yuv420p")
    amount = 0.18 if level == "full" else 0.12
    z = f"1+{amount}*on/{frames}" if zoom_in else f"{1 + amount}-{amount}*on/{frames}"
    # Pan across the frame while zooming: foreground/background separation.
    pan = 0.06 if level == "full" else 0.04
    x = (f"iw/2-(iw/zoom/2)+iw*{pan}*(on/{frames}-0.5)" if zoom_in else
         f"iw/2-(iw/zoom/2)-iw*{pan}*(on/{frames}-0.5)")
    filt = (f"zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={width}x{height}:fps={fps},"
            "setsar=1,format=yuv420p")
    if level == "full":
        filt += "," + dip_fade(seconds)
    return filt


def grade_filter(vertical=False, captions_path=None):
    """Colour grade + vignette (+ captions burn-in when enabled)."""
    contrast = 1.08 if vertical else 1.06
    saturation = 1.12 if vertical else 1.10
    filt = f"eq=contrast={contrast}:saturation={saturation},vignette=PI/5"
    if captions_path:
        filt += f",ass={captions_path}"
    return filt
