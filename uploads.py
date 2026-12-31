"""Upload restriction handling: classify YouTube errors, record run status.

Maqsad: long video restriction/quota par ruk jaye to poora run crash na ho;
standalone Shorts phir bhi try hon, aur wajah brain.json mein record ho jaye
taake audit report mein saaf nazar aaye.
"""
import datetime as dt
import json
import os
import subprocess

BRAIN = "brain.json"

NEXT_STEPS = {
    "quota": "YouTube API quota khatam hai. Quota roz Pacific time midnight par "
             "reset hota hai; tab tak uploads ruk sakti hain. Volume kam "
             "rakhein ya quota increase request karein.",
    "upload_limit": "Channel ki daily upload limit lag gayi hai. YouTube "
                    "Studio mein phone verification aur advanced features "
                    "on karein; limit aam tor par 24 ghante mein hat jati hai.",
    "forbidden": "YouTube ne upload mana kiya hai (restriction). YouTube "
                 "Studio > Settings > Channel > Feature eligibility check "
                 "karein, aur koi strike/warning ho to woh pehle clear karein.",
    "auth": "Login token ka masla hai. YT_REFRESH_TOKEN dobara banana hoga "
            "sahi scopes ke saath.",
    "transient": "Temporary network/server error tha. Agla run khud dobara "
                 "koshish karega.",
    "other": "Upload error ki exact wajah GitHub Actions run log mein hai.",
}


def classify_error(error):
    """YouTube upload error ko simple class mein badlo."""
    text = f"{type(error).__name__}: {error}".lower()
    content = getattr(error, "content", b"")
    if isinstance(content, bytes):
        text += " " + content.decode("utf-8", "ignore").lower()
    status = getattr(getattr(error, "resp", None), "status", None)
    if "quotaexceeded" in text or "quota exceeded" in text or "dailylimitexceeded" in text:
        return "quota"
    if "uploadlimitexceeded" in text or "upload limit" in text:
        return "upload_limit"
    if status in (401,) or "invalid_grant" in text or "unauthorized" in text:
        return "auth"
    if status == 403 or "forbidden" in text or "insufficient" in text:
        return "forbidden"
    if status in (500, 502, 503, 504) or "timeout" in text or "connection" in text:
        return "transient"
    return "other"


def should_try_shorts(error_class):
    """Long fail honay par Shorts try karna faidamand hai ya nahi."""
    return error_class not in ("auth",)


def record_status(kind, status, error_class="", detail=""):
    """brain.json mein last_run record karo (live workflow brain.json save
    karta hai, is liye workflow change ke baghair status persist hota hai)."""
    try:
        with open(BRAIN, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {"videos": {}, "market": {}}
    data["last_run"] = {
        "kind": kind,
        "status": status,
        "error_class": error_class,
        "detail": str(detail)[:300],
        "next_step": NEXT_STEPS.get(error_class, ""),
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    tmp = BRAIN + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, BRAIN)
    return data["last_run"]


def last_status():
    try:
        with open(BRAIN, encoding="utf-8") as f:
            return json.load(f).get("last_run") or {}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def cleanup_tracked(keep):
    """Live workflow sirf chand state files commit karta hai. Baqi tracked
    files mein unstaged changes reh jayein to git pull --rebase fail ho jata
    hai (Save state error). Is liye run ke aakhir mein woh changes wapas
    kar do jo workflow commit nahi karega."""
    try:
        out = subprocess.run(["git", "diff", "--name-only"],
                             capture_output=True, text=True, timeout=30)
        changed = [x.strip() for x in out.stdout.splitlines() if x.strip()]
        restore = [x for x in changed if x not in keep]
        if restore:
            subprocess.run(["git", "checkout", "--"] + restore,
                           capture_output=True, text=True, timeout=30)
            print(f"   cleanup: unstaged tracked changes restored: {restore}")
        return restore
    except Exception as e:
        print(f"[WARN] cleanup failed: {type(e).__name__}")
        return []
