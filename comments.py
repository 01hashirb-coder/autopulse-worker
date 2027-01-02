"""Auto comment replies: audit har dafa naye comments parhe, video ke
hisaab se English mein proper reply de. Spam/link/abuse skip, apne
comment ka reply kabhi nahi, ek comment ka reply sirf ek dafa."""
import os, re


MAX_PER_RUN = int(os.environ.get("COMMENT_REPLIES_PER_RUN", "10"))
SPAM = re.compile(r"(https?://|www\.|whatsapp|telegram|crypto|bitcoin|"
                  r"free money|check my channel|subscribe to me|"
                  r"earn \$|investment|loan)", re.I)
ABUSE = re.compile(r"\b(kill yourself|kys|hate you|stupid channel)\b", re.I)


def should_reply(text, author_channel_id, own_channel_id, already):
    text = (text or "").strip()
    if not text or already:
        return False
    if author_channel_id and author_channel_id == own_channel_id:
        return False
    if SPAM.search(text) or ABUSE.search(text):
        return False
    return True


def make_reply(video_title, comment_text, author_name=""):
    prompt = f"""You reply to comments on a YouTube documentary channel
about unsolved mysteries. Write ONE warm, natural English reply
(1-3 sentences, max 60 words) to this comment, specific to the video.
Answer their question if they asked one, honestly: if the case is
unsolved, say so, never invent facts. Thank them naturally, invite
their theory or opinion. No hashtags, no links, no "as an AI",
no begging for subscribe. Return JSON {{"reply": "..."}}.

Video title: {video_title}
Comment by {author_name or 'a viewer'}: {comment_text[:500]}"""
    import worker
    out = worker.call_gemini_json(
        prompt, schema={"type": "OBJECT", "properties": {
            "reply": {"type": "STRING"}}, "required": ["reply"]},
        rounds=1)
    reply = ((out or {}).get("reply") or "").strip()
    if not reply or len(reply) > 500 or SPAM.search(reply):
        # Gemini fail ho to bhi reply jaye: simple English fallback
        return ("Thank you for watching and for sharing your thoughts. "
                "This case is still unsolved, which is exactly why it "
                "stays with us. What is your theory about what really "
                "happened?")
    return reply


def auto_reply(yt, videos, log):
    """Naye comments ko reply; log['_comments'] mein replied ids."""
    if os.environ.get("AUTO_REPLY_COMMENTS", "on").lower() in (
            "0", "off", "no"):
        return [], {"status": "off"}
    titles = {v["id"]: v["snippet"]["title"] for v in videos}
    channel_id = videos[0]["snippet"]["channelId"] if videos else None
    if not channel_id:
        return [], {"status": "no channel id"}
    replied = set(log.get("_comments", []))
    done = []
    try:
        res = yt.commentThreads().list(
            part="snippet,replies", allThreadsRelatedToChannelId=channel_id,
            order="time", maxResults=50, textFormat="plainText").execute()
    except Exception as e:
        print(f"[WARN] Comments fetch failed: {type(e).__name__}: {e}")
        return [], {"status": f"fetch failed: {type(e).__name__}"}
    for thread in res.get("items", []):
        if len(done) >= MAX_PER_RUN:
            break
        top = thread["snippet"]["topLevelComment"]
        cid = top["id"]
        snip = top["snippet"]
        author_id = (snip.get("authorChannelId") or {}).get("value")
        own_replied = any(
            (r["snippet"].get("authorChannelId") or {}).get("value")
            == channel_id
            for r in (thread.get("replies") or {}).get("comments", []))
        if not should_reply(snip.get("textDisplay"), author_id,
                            channel_id, cid in replied or own_replied):
            if cid not in replied and (SPAM.search(snip.get("textDisplay")
                                                   or "")
                                       or own_replied):
                replied.add(cid)  # dobara check na ho
            continue
        video_id = thread["snippet"].get("videoId")
        reply = make_reply(titles.get(video_id, "this documentary"),
                           snip.get("textDisplay", ""),
                           snip.get("authorDisplayName", ""))
        if not reply:
            continue
        try:
            yt.comments().insert(part="snippet", body={"snippet": {
                "parentId": cid, "textOriginal": reply}}).execute()
        except Exception as e:
            print(f"[WARN] Comment reply failed: {type(e).__name__}: {e}")
            continue
        replied.add(cid)
        done.append({"video": titles.get(video_id, video_id),
                     "comment": (snip.get("textDisplay") or "")[:120],
                     "reply": reply})
        print(f"[OK] Comment reply: {reply[:80]}")
    log["_comments"] = sorted(replied)[-500:]
    return done, {"status": "ok", "threads": len(res.get("items", [])),
                  "replied": len(done)}
