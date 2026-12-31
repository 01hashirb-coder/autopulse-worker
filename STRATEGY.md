# AutoPulse growth & monetisation strategy

Research date: 2026-12-31. Goal: views + earning, monetisation as fast as
realistically possible, high-CPM Tier-1 English audience, mostly free APIs
for now, paid upgrades later. **Nothing here guarantees views, revenue or
acceptance into the Partner Program.** YouTube publishes no per-niche CPM
and no ranking formula; figures below are third-party planning estimates.

## 1. The deadline that matters most

Full ad monetisation today needs **1,000 subscribers + 4,000 qualified
watch hours in 12 months OR 10 million qualified Shorts views in 90 days**.
From **1 February 2027**, new applicants need **8,000 watch hours or
20 million Shorts views** (subscribers unchanged). A lower fan-funding
tier (500 subs + 3,000 hours / 3M Shorts views) exists in listed
countries; Pakistan was reported as main-tier only, so plan for the full
tier. Applying before 1 Feb 2027 under the current bars is therefore the
single biggest lever available this month — every day of watch time now
counts double compared with February.

Sources: https://editlogic.io/youtube-partner-program-explained/ ·
https://trybeacademy.com/youtube-partner-program/ ·
https://growthlens.me/learn/youtube-partner-program-requirements-2026

Policy guardrail: content must be original/authentic and **not
mass-produced, generic, repetitive or manipulative** ("inauthentic
content", renamed July 2025). AI tools are allowed; interchangeable
templated videos are not monetisable, and realistic synthetic content
must be disclosed. This is why AutoPulse varies substance per video
(research dossier, sources, distinct angles/formats, quality gate)
instead of only varying surface details, and why volume must never
outrun quality.
Source: https://support.google.com/youtube/answer/1311392?hl=en&linkId=64683472

## 2. High-CPM audience and angles

Advertisers pay most where a customer is worth most: finance/investing
(roughly $12–50+ CPM), insurance/legal ($15–60), business/SaaS
($12–40), real estate ($12–35), tech/AI ($8–25) for mostly-US audiences;
entertainment/gaming sit near $1–8. Geography multiplies this: US/UK/
Canada/Australia viewers are worth several times lower-tier audiences.
CPM is what advertisers pay; creator RPM is lower and depends on watch
time, mid-rolls (8+ minute videos), season (Q4 highest) and fill rate.
Sources: https://editlogic.io/highest-cpm-youtube-niches/ ·
https://vidiq.com/blog/post/most-profitable-youtube-niches/ ·
https://alanspicer.com/tag/niches/

Case Unclosed stays a mystery channel — random category hopping would
destroy identity, suggested-traffic clustering and the monetisation
review. Instead `strategy.py` scores topics toward high-CPM angles
*inside* mystery, in priority order:

1. Money crime: heists, fraud, Ponzi schemes, vanished fortunes, ransoms
2. Business empire collapses, insurance/legal mysteries, court cases
3. Tech/AI/crypto/internet mysteries, ciphers, lost passwords/signals
4. Aviation mysteries (flights, black boxes, vanished pilots)
5. Maritime/ship/lighthouse mysteries (very visual, evergreen)
6. Historical cold cases and expeditions; science phenomena
7. True-crime cold cases (advertiser care: no graphic gore up front)
8. Property/place mysteries (mansions, hotels, abandoned towns)

Tier-1 targeting is packaging, not geography settings: fluent English
narration/captions, US/UK/CA/AU subjects and place names where truthful,
dollar amounts, titles a US viewer understands in one second.

## 3. What actually drives views

Discovery is several surfaces, not one algorithm. Browse/Suggested
optimise for satisfied watch time — roughly P(click) × P(satisfied watch
| click). Packaging (title + thumbnail as one unit) earns the click;
retention, session continuation and satisfaction earn distribution.
Half of channels sit at 2–10% impressions CTR; CTR normally falls as a
video reaches broader audiences. Search rewards relevance (title,
description first lines, chapters) plus engagement. Shorts run on
swipe-vs-watch in the first seconds, replays and shares; metadata
matters less. Practical rules encoded in `strategy.packaging_guidance()`
and `quality.py`:

- Title 40–60 chars, curiosity gap, truthful payoff, deciding words first
- Thumbnail: one focal subject, high contrast, **max 3 words**, never
  repeating the title, readable at mobile size
- First 30 seconds visibly deliver the title/thumbnail promise; open on
  the strangest true detail, no greeting/intro
- Re-hook every 3–4 scenes; answer the opening question near the end
- Description first two lines: primary search phrase + payoff, then
  chapters/sources/credits; tags only when relevant to the exact subject
- Series/playlists/watch-next links feed Suggested and session time

Sources: https://fampam.com/how-to-get-more-views-on-youtube/ ·
https://socialpanda.io/blog/how-to-get-more-views-on-youtube/ ·
https://github.com/sergebulaev/youtube-skills/blob/HEAD/references/algorithm-heuristics.md

Shorts funnel: treat each Short as a trailer for one long video (spoken
callout + description link + pinned comment + related-video link in
Studio where available). Evidence is mixed that Shorts lift long-form
automatically; a few strong Shorts beat dozens of weak ones, and
long-form is where watch hours, subscribers and RPM live. Clip parts
therefore always point to the full documentary.
Sources: https://framewizards.com/blog/youtube-shorts-to-long-form-playbook/ ·
https://usposted.com/blog/shorts-to-long-video-case-study/

## 4. Free API stack (current) and limits

| Service | Use | Free limit (check your dashboard) | Licence / notes |
|---|---|---|---|
| Gemini API | script, critic, SEO | Flash ~20 req/day, Flash-Lite ~500/day on reported free projects; limits vary, per project, reset midnight PT | Prefer Flash-Lite for volume, Flash for final polish; budget guard degrades passes |
| YouTube Data API | trends, upload, audit | 100 uploads/day bucket, 100 searches/day, 10,000 other units/day (reported 2026 buckets) | Trend brief cached 12 h (~101 units/fetch) |
| YouTube Analytics API | retention, watch time | OAuth scope `yt-analytics.readonly` needed | Impressions/CTR need Reporting API reach reports or Studio |
| Pixabay API | stock video/photo | 100 req/60 s per key, cache 24 h | Content License, commercial use, no credit required; no standalone resale, care with brands/people |
| Wikimedia Commons | archive photos | no key | Only public-domain/CC0 accepted by `visuals.py`; check per-file rights |
| edge-tts | voiceover | free, unofficial endpoint | No SLA; keep fallback voice path in mind |
| Pollinations | thumbnail background | free, no key | AI image; verify output, synthetic-media disclosure on upload |
| Procedural ffmpeg music | background bed | free, generated locally | Copyright-safe by construction |

Sources: https://imisofts.com/blog/gemini-api-free-tier-limits/ ·
https://www.aifreeapi.com/en/posts/google-gemini-api-free-tier ·
https://sapphirekit.com/blog/best-stock-photo-library-for-developers/ ·
https://blog.laozhang.ai/en/posts/free-image-api

Not adopted: Pexels API (new keys reported paused), paid stock/TTS/image
services, scraping tools. `strategy.budget_plan()` tracks estimated daily
Gemini/YouTube/Pixabay usage in `budget_ledger.json` against soft caps
(`BUDGET_GEMINI_CALLS_DAY`, `BUDGET_YOUTUBE_UNITS_DAY`,
`BUDGET_PIXABAY_CALLS_DAY`) and degrades gracefully — fewer script
passes/clips — instead of failing mid-run. Note the ledger is per-runner
state; until workflow state-save includes it, treat it as an estimate.

## 5. 30-day monetisation plan (realistic, no guarantees)

Reality check: 4,000 watch hours in 30 days = ~133 hours/day. At 4
minutes average view duration that is ~2,000 views/day sustained, plus
1,000 subscribers. Possible only if several videos break out; the plan
maximises the chance and, failing that, banks watch time before the
February bar doubles.

- **Days 1–3:** publish on the live schedule; verify first runs end to
  end (voice, captions, thumbnail, chapters, disclosure, no duplicates).
  Fix defects before raising volume. Set channel keywords/about for
  Tier-1 mystery search; create playlists by angle (money crimes,
  aviation, maritime, cold cases).
- **Days 4–10:** lean topic selection to money/business/tech/aviation
  angles via strategy score; 8+ minute long videos for mid-roll
  eligibility later; every Short points to its long video. Auditor
  experiments: one variable at a time, only with enough data.
- **Days 11–20:** double down on whichever angle/hook/title pattern the
  brain + analytics show retaining best; make sequels/series around any
  outlier topic (new case, same cluster) to feed Suggested. Cut formats
  with weak retention instead of adding volume.
- **Days 21–30:** check `channel_report.md` monetisation pace daily.
  If pace projects eligibility before 31 Jan, protect quality and apply
  the moment thresholds are met in Studio > Earn. If not, keep banking
  hours — the February bar is higher, so January watch time is precious.
- **Always:** no clickbait mismatch, no graphic thumbnails, sources in
  description, synthetic-media disclosure, copyright manifest clean.

## 6. Paid upgrade path (later, in order)

1. Gemini paid tier (removes the tightest free bottleneck: script passes)
2. Better TTS voice (retention + brand) once revenue covers it
3. Licensed music library + premium stock for hero shots/thumbnails
4. Thumbnail/image generation with commercial terms + A/B tooling
5. Only then: more volume. Paid tools buy quality/consistency first.

## 7. Backup / rollback

- Pre-2.0 backup: `~/workspace/backups/autopulse-pre-2.0-f2361f8.tar.gz`
  (parent-saved) and GitHub history before PR #1 (commit `f2361f8`).
- Rollback code: revert the PR #1 merge commit on GitHub, or restore the
  tarball files and push. State files (`registry.json`, `brain.json`,
  `used_topics.json`, `shorts.json`) are additive; old code ignores new
  ones, so rollback does not need state surgery.
- Rollback behaviour without code change: set `QUALITY_GATE=skip`,
  `SCRIPT_PASSES=1`, `CLIPS_PER_LONG=1`, `FX_LEVEL=off`,
  `CAPTIONS=off`, or `PRIVACY=private` in workflow env.
- Workflow/schedule files are still blocked by the GitHub App workflows
  permission; new code currently runs on the old schedules. Morning
  publish = push workflow files once permission allows, then verify.

## 8. Morning publish checklist

1. Run `python -m unittest discover -s tests` + `python -m compileall`.
2. Push Phase 4 files (strategy.py, STRATEGY.md, tests, wiring) via PR.
3. Push workflow files if workflows permission now allows; confirm
   schedules (5 long/day, clip parts, extra Shorts, hourly audit) and
   state-save includes `registry.json`, `trend_cache.json`,
   `channel_report.md`, `budget_ledger.json`.
4. One private/dry-run workflow run; watch the full video + one Short:
   hook, captions, audio ducking, thumbnail at mobile size, chapters,
   description sources/credits, synthetic-media disclosure.
5. Check `channel_report.md` monetisation pace + budget mode; confirm
   Gemini model choice fits free limits (Flash-Lite for volume).
6. Rotate the exposed Pixabay key; re-issue refresh token with
   `yt-analytics.readonly` for retention learning.
7. Go public on schedule; check first public run's gate/strategy logs.


## Phase 5 additions

- Impressions are earned by packaging x demand: every pack now logs
  an impression proxy (title curiosity, thumbnail readability, trend
  demand signal) and viral blockers (weak hook, no open loop, generic
  or repeated footage, thumbnail/title mismatch) before publish.
- Content shifts automatically when a cluster stops earning views:
  3-4 mature weak videos trigger a move to the next high-CPM cluster
  with cooldown and history in `content_shift.json`.
- Deliberately NOT done, for policy reasons: deleting/re-uploading
  videos to chase response (reused/spam risk), hashtag/keyword
  stuffing (YouTube ignores excess hashtags and irrelevant tags hurt
  discovery), and scraping YouTube Audio Library (no API download;
  mood beds are procedural or owner-licensed instead).
