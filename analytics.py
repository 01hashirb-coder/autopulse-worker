"""YouTube Analytics signals for self-learning (graceful when unavailable).

Needs the OAuth scope https://www.googleapis.com/auth/yt-analytics.readonly
on the refresh token. Without it every function returns {} and the system
falls back to public views/likes. Impressions/CTR are NOT in the Analytics
API; they come from the Reporting API reach reports (documented next step
in README) or YouTube Studio.
"""
import datetime as dt
import os

ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
METRICS = ("views,estimatedMinutesWatched,averageViewDuration,"
           "averageViewPercentage,subscribersGained,subscribersLost,"
           "likes,comments,shares")


def parse_report(headers, rows):
    """Pure: turn an Analytics API table into {video_id: {metric: value}}."""
    names = [h.get("name") for h in headers or []]
    out = {}
    for row in rows or []:
        record = dict(zip(names, row))
        video_id = record.pop("video", None)
        if video_id:
            out[video_id] = {k: _num(v) for k, v in record.items()}
    return out


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return value


def signal_score(metrics):
    """Pure: one comparable score; retention weighs most, then watch time."""
    if not metrics:
        return 0.0
    retention = float(metrics.get("averageViewPercentage", 0) or 0)
    minutes = float(metrics.get("estimatedMinutesWatched", 0) or 0)
    subs = float(metrics.get("subscribersGained", 0) or 0)
    views = float(metrics.get("views", 0) or 0)
    return round(retention * 2 + min(minutes, 5000) / 50 + subs * 5
                 + min(views, 10000) / 200, 2)


def _credentials():
    from google.oauth2.credentials import Credentials
    return Credentials(
        None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"])


def fetch_video_signals(video_ids, days=28):
    """Best-effort Analytics fetch. Returns {} on any failure/missing scope."""
    ids = [v for v in (video_ids or []) if v][:50]
    if not ids:
        return {}
    try:
        from googleapiclient.discovery import build
        yt = build("youtubeAnalytics", "v2", credentials=_credentials())
        end = dt.date.today()
        start = end - dt.timedelta(days=days)
        result = {}
        for i in range(0, len(ids), 20):  # filter length limits
            chunk = ids[i:i + 20]
            resp = yt.reports().query(
                ids="channel==MINE",
                startDate=start.isoformat(), endDate=end.isoformat(),
                metrics=METRICS, dimensions="video",
                filters="video==" + ",".join(chunk)).execute()
            result.update(parse_report(resp.get("columnHeaders"),
                                       resp.get("rows")))
        for metrics in result.values():
            metrics["signal_score"] = signal_score(metrics)
        return result
    except Exception as e:  # missing scope, quota, network: never fatal
        print(f"[WARN] Analytics unavailable ({type(e).__name__}); "
              f"add scope {ANALYTICS_SCOPE} to the refresh token")
        return {}
