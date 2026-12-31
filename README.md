# AutoPulse 2.0 — Cloud Worker

Automated YouTube documentary system: trend + channel research, multi-pass
script writing/review, human-paced voiceover, stock + archive visuals,
animated karaoke captions, FX/3D-like parallax motion, background ambience
with ducking, thumbnail variants, quality gate, long videos clipped into
Shorts parts plus extra Shorts, hourly audit, self-learning, trend
intelligence (niche tag/pattern/outlier analysis) and a daily
channel-manager report.

Views/revenue are never guaranteed. The system is built to improve the
inputs that drive them (topic choice, hook, retention, packaging) and to
avoid uploading weak or duplicate videos publicly.

## Security first

- **Rotate the Pixabay API key now.** An earlier version of this README
  contained a real key value in a public repo. Deleting the line is not
  enough: create a new key in Pixabay, update the GitHub secret, and
  revoke the old key.
- Never commit API keys, OAuth tokens or `.env` files. Use GitHub Secrets.

## GitHub Secrets to add

Repo **Settings -> Secrets and variables -> Actions -> New repository secret**:

- `YOUTUBE_API_KEY`
- `GEMINI_API_KEY`
- `PIXABAY_API_KEY` (new/rotated key only)
- `YT_CLIENT_ID`
- `YT_CLIENT_SECRET`
- `YT_REFRESH_TOKEN`

### OAuth scopes for the refresh token

- `https://www.googleapis.com/auth/youtube` (upload + edit metadata/thumbnails)
- `https://www.googleapis.com/auth/yt-analytics.readonly` (retention,
  watch time, subscribers — used by the self-learning brain and audit)

Without the analytics scope the system still runs, but learning falls back
to public views/likes only. Thumbnail impressions/CTR are not in the
Analytics API; they come from the YouTube Reporting API reach reports
(`channel_reach_basic_a1`) — that integration is the documented next step.

## How it runs

| Workflow | Schedule (UTC) | What |
|---|---|---|
| AutoPulse Cloud Worker | 01:17, 05:17, 09:17, 13:17, 17:17 | 5 long videos/day, each clipped into 3 Shorts parts |
| AutoPulse Shorts | 03:37, 08:37, 15:37, 20:37 | 4 extra Shorts/day |
| AutoPulse Audit | hourly at :47 | Health check, report, data-gated title/thumbnail experiments |
| Tests | push / PR | Compile + unit tests, no secrets |

All workflows share one concurrency group so state files
(`registry.json`, `brain.json`, `used_topics.json`, `shorts.json`,
`audit.json`) cannot commit-conflict.

**Upload volume math (default):** 5 long + 5x3 clip parts + 4 extra
Shorts = **24 uploads/day**. That is a lot for a new channel: it can dilute
retention signals, burn Gemini/Pixabay/YouTube quota, and look
mass-produced to YouTube's inauthentic-content review. The quality gate
privates weak long videos (clip parts inherit that privacy), but volume
alone does not create views. To reduce: set `CLIPS_PER_LONG=1` (or `0`),
remove cron entries (for example one long video/day while retention is
unproven), or cut the extra Shorts schedule. If quota errors appear,
reduce frequency first.

## Quality gate

Every long-video pack is scored (topic novelty vs the unified registry,
hook, script length, fact-risk phrases, cliches, thumbnail text).
Weak output does not silently go public:

- `QUALITY_GATE=private` (default): upload as private instead of public
- `QUALITY_GATE=skip`: do not upload at all
- `QUALITY_GATE=off`: always public (not recommended)
- `QUALITY_MIN_SCORE=60`: minimum score to go public

Duplicate topics (including aliases such as Flannan Isles / Eilean Mor)
are hard failures. Long videos and Shorts share one topic registry.

## Test safely before going live

Actions tab -> **AutoPulse Cloud Worker** -> Run workflow with
`privacy=private` (and optionally `dry_run=true` to render without any
upload). Check the private video, thumbnail variants in `work/thumb_*.jpg`,
voice, music bed and subtitles before scheduling public uploads.

## Useful env vars

- `SCRIPT_PASSES` (default 3): draft + critic/fact/retention review passes
- `VOICE`, `VOICE_RATE` (default `-4%`), `VOICE_PITCH` (default `-2Hz`),
  `VOICE_PAUSE_SECONDS` (default `0.35`)
- `BACKGROUND_MUSIC=off`: disable ambience/music bed. Put licensed tracks
  in `assets/music/` to use real music; otherwise a copyright-safe
  procedural dark ambient bed is generated with ffmpeg.
- `CLIPS_PER_LONG` (default 3): Shorts parts clipped from each long video
  (Part 1/2/3, each standalone, linked to the full documentary). `0` = none.
- `CAPTIONS` (`on`/`off`, default on), `CAPTION_STYLE`
  (`karaoke`/`bold`/`minimal`): animated word-by-word captions on long
  videos and Shorts, with hook pop-in and Shorts-safe margins.
- `FX_LEVEL` (`off`/`light`/`full`, default `light`): parallax Ken Burns
  on stills, push-in/pan on stock; `full` adds stronger motion and
  dip-to-black scene transitions. Every FX graph has a plain fallback.
- `NICHE_QUERY`, `PRIVACY`, `DRY_RUN` (dry run also renders clip parts)
- `AUDIT_MIN_VIEWS` (default 10): minimum data before a metadata experiment
- `TREND_CACHE_HOURS` (default 12): how long a trend brief is reused
  across the day's runs before refetching (quota saver)

## Self-learning

`brain.py` studies your channel + niche winners, picks title/hook/thumbnail
styles (explore/exploit), and records the plan for every upload. With the
analytics scope it also weighs retention and watch time, not just views.
The auditor changes only one variable at a time (thumbnail, then title),
waits 7 days between experiments on a video, and needs minimum age/data
before touching anything — hourly tag churn helps nobody.

## Copyright safety

Only known-safe assets enter a video, and every asset is recorded in
`work/assets.json` (source, licence, id/URL) for audit:

- Pixabay stock video/photos — Pixabay Content License
- Wikimedia Commons archive photos/maps — **public domain / CC0 only**;
  any other or unknown licence is rejected automatically
- Background ambience — procedural ffmpeg generation (no copyright), or
  your own licensed tracks in `assets/music/` (your licence to verify)
- AI thumbnail + AI narration — disclosed via `containsSyntheticMedia`

Description credits are generated from the manifest. This reduces
copyright/monetisation risk but cannot guarantee Partner Program
acceptance: YouTube also judges originality and repetitiveness of the
channel as a whole, so keep topics/angles genuinely varied.

## SEO / discovery packaging

Valid chapters (first at 0:00, 10s+ gaps, 3+ or none), sources section
from the research pass, credits, deduped hashtags/tags, watch-next links
and playlist hygiene (auditor), and a pinned-comment question saved to
`pinned_comments.json` (the API cannot pin; pin it in YouTube Studio).
Nothing here can force YouTube to send views — it makes the packaging
clear and clickable so the algorithm and viewers can do their part.

## Trend intelligence (SEO partner)

Before writing, the system analyses the niche itself with the existing
YouTube Data API key (`trends.py`, one `search.list` + one `videos.list`
per cache window — no scraping, no new services):

- **Tags** the niche rewards, weighted by video performance
- **Title patterns**: median length, question/number/colon rates,
  recurring power words and phrases
- **Hook phrases** and saturated/cliche phrasing to avoid
- **Outliers**: videos with views/day far above the niche median —
  study the angle, never copy the title/topic
- **Topic clusters + underserved angles**: strong views, few videos

The compact trend brief is injected into the long-video, Shorts and
auditor-repackaging prompts. Final tags merge the pack's tags with
trend tags **only when relevant to the exact topic/title/niche** —
irrelevant trending-tag stuffing is filtered out because it hurts
discovery. Tag count/length/total-character limits are enforced.
The brief is cached in `trend_cache.json` for `TREND_CACHE_HOURS`
(default 12), so the day's 5 long runs + Shorts share one fetch.
Every upload records the trend snapshot it used (top tags, used tags,
title pattern flags) in `registry.json` for later learning.

## Channel-manager report

The hourly auditor also writes `channel_report.md`: videos published
today/last 7 days, total views, retention + watch time when the
analytics scope is available, top videos, experiments running,
next underserved angles from the trend brief, health checks (missing
secret *names* only, state-file JSON validity, workflow presence,
duplicate-topic alarm) and any API/quota errors from the run.
Health lines are printed as `[HEALTH] ...` in the workflow log.
No external notifications are sent.

## Growth & monetisation strategy

See [STRATEGY.md](STRATEGY.md) for the full research, 30-day plan,
free-API limits, paid upgrade path, rollback and morning checklist.
In code (`strategy.py`): topics are scored for high-CPM mystery-adjacent
angles (money crime, business collapse, tech, aviation, maritime),
Tier-1 English appeal, advertiser-friendliness, evergreen value, visual
availability and trend fit (`STRATEGY_WEIGHT_*`, `STRATEGY_MIN_SCORE`
default 30 — below it a video uploads private). Packaging rules
(title/thumbnail as one unit, max 3 thumbnail words, first-30-seconds
promise) feed prompts and the quality gate. The auditor report shows
monetisation pace toward 1,000 subs + 4,000 watch hours / 10M Shorts
views (bars double for new applicants on 2027-02-01) and a free-tier
budget guard (`BUDGET_GEMINI_CALLS_DAY`, `BUDGET_YOUTUBE_UNITS_DAY`,
`BUDGET_PIXABAY_CALLS_DAY`) that reduces script passes/clips instead of
failing when soft caps approach. No views or revenue are guaranteed.

## Phase 5: relevance, suspense, mood, content shift

- **Clip relevance gate** (`viral.py`, `CLIP_MIN_RELEVANCE` default 34):
  every stock clip is scored against its scene query before use;
  irrelevant/generic clips are rejected and re-searched with concrete
  queries. The old generic "dark mystery" fallback is off unless
  `CLIP_GENERIC_FALLBACK=on`. No relevant clip means archive
  photo/map or a generated chapter card — never irrelevant filler.
- **True Shorts gate**: every Short/clip part is ffprobe-checked
  before upload (vertical + `SHORT_MAX_SECONDS`, default 180).
  Horizontal or over-long files are skipped, never uploaded hoping
  #Shorts will fix them.
- **Description order**: detail, timeline/chapters, sources,
  credits + licence, hashtags, same tags comma-separated, engaging
  words. Hashtags are capped at 15 relevant ones on purpose: YouTube
  shows only the first three above the title and ignores ALL hashtags
  past 60, and irrelevant keyword stuffing hurts discovery.
- **Mood music + voice** (`mood.py`, `MUSIC_MOOD`, `VOICE_ENHANCE`):
  suspense/dramatic/dark/tense/calm/investigative/hopeful procedural
  beds matched to the story, sidechain-ducked under an EQ/compressed
  voice at -14 LUFS. YouTube Audio Library has no API download and is
  never scraped; owner-licensed `assets/music/` files (named after
  the mood) win when present. Everything is licence-manifested.
- **Hook + suspense**: spoken hook and on-screen hook text in scene 1,
  open question in 15s, mid-video re-hook, payoff near the end.
  `viral.viral_blockers` checks this plus thumbnail/title match,
  generic/repeated footage and an impression proxy before publish;
  optional Gemini vision frame check (`VISION_CHECK=auto|on|off`)
  privates a video with 2+ irrelevant sampled frames.
- **Content-shift engine** (`shift.py`, `content_shift.json`): if the
  last 3-4 mature videos all stay under
  `SHIFT_WEAK_VIEWS_PER_DAY` (default 5), the next videos shift
  cluster toward high-CPM angles (money, business, tech, aviation,
  maritime, history, science) with a cooldown so it cannot thrash.
- **30-minute channel recheck**: the auditor rechecks ALL videos
  (long + Shorts) for health/views pace/packaging and logs impression
  proxies. Title/thumbnail experiments stay data-gated, one variable
  at a time. Videos are never deleted/re-uploaded to chase response —
  that risks reused/spam policy. The `*/30` audit cron is ready in
  the local workflow file; workflow files still cannot be pushed
  until the GitHub App has workflows permission, so the live audit
  schedule is unchanged until then.

## Tomorrow: frontend + TikTok/Instagram

Not implemented yet — extension points are ready:

- Upload functions already return the YouTube video id and record
  topic/kind/date/trend snapshot in `registry.json`; a cross-posting
  step can hook in right after `worker.upload()` / `upload_clip()`
  and `shorts.upload()` using the rendered files (`final.mp4`,
  `work/clip_part_N.mp4`, `short.mp4`) plus pack title/tags.
- `channel_report.md` + `registry.json` + `brain.json` are the data
  a frontend dashboard would read; no backend change needed.
- TikTok/Instagram posting will need their own official APIs/OAuth
  and app review — plan for that before promising schedules.

## Testing

`python -m unittest discover -s tests` (77 tests: registry/dedup, quality
gate, analytics parsing, captions, clip parts, chapters/SEO, licence
manifest, FX filter builders, trend analysis/tag relevance/cache,
channel report/health checks) plus `python -m compileall`. CI runs both
on push/PR with no secrets. A local synthetic ffmpeg smoke render
(captions + FX full + still parallax, 1080x1920) was verified during
development; real API/upload paths still need a private/dry-run workflow
test with the owner's secrets before public scheduling.
