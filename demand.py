"""Views-first topic demand check.

Purane mashhoor cases par hazaron videos hain; naye channel ki video wahan
nazar hi nahi aati. Upload se pehle YouTube search se dekho: is topic par
kitni competition hai, top videos ko kitne views mil rahe hain, aur kya
exact wahi title pehle se maujood hai. Saturated topic public nahi hoga
jab tak angle waqai naya na ho.
"""
import re

STOP = {"the", "a", "an", "of", "that", "nobody", "can", "explain",
        "unsolved", "mystery", "mysteries", "documentary", "what",
        "happened", "to", "in", "on", "and", "with", "from"}


def _tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower())
            if t not in STOP and len(t) > 2}


def score_demand(topic, title, results):
    """results: [{title, views, age_days}] top search results.
    Return score 0-100 (zyada = behtar mauqa), saturated flag, reasons."""
    if not results:
        return {"score": 70, "saturated": False,
                "reasons": ["search data nahi mila, neutral score"]}
    topic_tokens = _tokens(topic) | _tokens(title)
    exact = 0
    views = []
    for r in results:
        rt = _tokens(r.get("title", ""))
        overlap = len(topic_tokens & rt) / max(len(topic_tokens), 1)
        if overlap >= 0.6:
            exact += 1
        try:
            views.append(int(r.get("views") or 0))
        except (TypeError, ValueError):
            pass
    avg_views = sum(views) / len(views) if views else 0
    reasons = []
    score = 80
    if exact >= 5:
        score -= 45
        reasons.append(f"{exact} videos bilkul isi topic par pehle se hain")
    elif exact >= 3:
        score -= 30
        reasons.append(f"{exact} videos isi topic par pehle se hain")
    elif exact >= 1:
        score -= 12
        reasons.append(f"{exact} video isi topic par hai")
    if avg_views >= 500_000:
        score -= 25
        reasons.append("top videos bare channels ki hain, competition sakht hai")
    elif avg_views >= 50_000:
        score -= 12
        reasons.append("competition darmiyani hai")
    elif 0 < avg_views < 5_000:
        score -= 8
        reasons.append("is topic ko log search hi kam karte hain")
    else:
        reasons.append("demand hai aur competition qabu mein hai")
    score = max(0, min(100, score))
    return {"score": score, "saturated": score < 40, "exact_matches": exact,
            "avg_top_views": round(avg_views), "reasons": reasons}


def fetch_search_results(api_key, query, max_results=10):
    """YouTube search API se top results + views. Quota: search 100 units,
    is liye din mein chand dafa hi chalega (har long video par ek)."""
    import requests
    r = requests.get("https://www.googleapis.com/youtube/v3/search",
                     timeout=30, params={
                         "key": api_key, "q": query, "part": "snippet",
                         "type": "video", "maxResults": max_results,
                         "order": "relevance"})
    r.raise_for_status()
    items = r.json().get("items", [])
    ids = [i["id"]["videoId"] for i in items if i.get("id", {}).get("videoId")]
    views = {}
    if ids:
        r2 = requests.get("https://www.googleapis.com/youtube/v3/videos",
                          timeout=30, params={
                              "key": api_key, "id": ",".join(ids),
                              "part": "statistics"})
        r2.raise_for_status()
        for v in r2.json().get("items", []):
            views[v["id"]] = int(v.get("statistics", {}).get("viewCount") or 0)
    return [{"title": i["snippet"]["title"],
             "views": views.get(i["id"]["videoId"], 0)}
            for i in items if i.get("id", {}).get("videoId")]
