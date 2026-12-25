# RIG-Video: release history

Every published release, newest first. Dates and times are when the GitHub Release was published, in IST. Each line
names the pull requests it shipped. Source: `gh release list` / `gh release view <tag>`. A release installs on the
machines through `.github/workflows/release.yml` (HANDOFF section 13); to go back, re-run that workflow with an older tag.

| Release | Published (IST) | Title | Pull requests |
|---|---|---|---|
| v1.1.27 | 2026-12-25 | demo switch: show the site working by day | #39 |
| v1.1.26 | 2026-12-22 | the site stays up | #38 |
| v1.1.25 | 2026-12-12 15:23 | t3/t8 ours per job; night fixes | #36 |
| v1.1.24 | 2026-12-12 01:50 | night run fixes | #35 |
| v1.1.23 | 2026-12-11 20:00 | tick where it goes | #34 |
| v1.1.22 | 2026-12-10 16:47 | home page shows at once | #33 |
| v1.1.21 | 2026-12-10 16:40 | home page loads fast | #32 |
| v1.1.20 | 2026-12-10 16:27 | description fits | #31 |
| v1.1.19 | 2026-12-10 16:17 | description fits | none (same code as v1.1.18) |
| v1.1.18 | 2026-12-10 16:13 | editable post text | #30 |
| v1.1.17 | 2026-12-10 15:57 | slim desk | #29 |
| v1.1.16 | 2026-12-10 15:48 | desk loads fast | #28 |
| v1.1.15 | 2026-12-10 14:25 | Facebook Page | #27 |
| v1.1.14 | 2026-12-10 14:00 | Instagram Reels | #25, #26 |
| v1.1.13 | 2026-12-10 05:02 | description without placeholder | #24 |
| v1.1.12 | 2026-12-10 02:03 | writer busy limits configurable | #23 |
| v1.1.11 | 2026-12-09 22:48 | 9:16 full -> anchor | #22 |
| v1.1.10 | 2026-12-09 22:25 | story descriptions, per-format nightly cap | #20, #21 |
| v1.1.9 | 2026-12-09 20:16 | night window 01:00-07:00 | #19 |
| v1.1.8 | 2026-12-09 18:25 | t7's GPU is ours alone at night | #18 |
| v1.1.7 | 2026-12-08 22:45 | night watch on t8 | #17 |
| v1.1.6 | 2026-12-07 20:13 | evening picks, footage search restart | #14, #15, #16 |
| v1.1.5 | 2026-12-04 19:46 | night run reliability | #12, #13 |
| v1.1.4 | 2026-12-02 19:28 | v1.1.4 | #11 |
| v1.1.3 | 2026-11-30 14:04 | anchor assembly fix | #10 |
| v1.1.2 | 2026-11-30 13:56 | night-window pipeline + faster clip check | #1–#9 |
| v1.1.1 | 2026-11-30 13:50 | night-window pipeline + faster clip check | #1–#8 (never installed) |
| v1.1.0 | 2026-11-30 13:40 | night-window pipeline + faster clip check | #1–#7 (never installed) |
| v1.0.6 | 2026-11-26 21:41 | v1.0.6 | before pull requests |
| v1.0.5 | 2026-11-25 23:34 | v1.0.5 | before pull requests |
| v1.0.4 | 2026-11-25 23:09 | v1.0.4 | before pull requests |
| v1.0.3 | 2026-11-25 22:40 | v1.0.3 | before pull requests |
| v1.0.2 | 2026-11-25 22:08 | v1.0.2 | before pull requests |
| v1.0.1 | 2026-11-25 18:29 | v1.0.1 | before pull requests |
| v1.0.0 | 2026-11-25 17:14 | v1.0.0 | before pull requests |

---

## v1.1.25: t3/t8 ours per job; night fixes (2026-12-12 15:23 IST, #36)

- **GPU hold on t3 and t8 per job** (owner rule 2026-12-12): `hosts/shared/gpuhold.sh` stops the other teams' GPU
  services listed in `gpuhold.units` (t3: `collect-bc-process`; t8: `robin-main-ollama`, `robin-embed-ollama`,
  `collect-ollama`, `mesh-llm`) while one of our jobs runs there, and starts exactly those again after our last job.
  t7 takes it with `store.hold("t3")` around every `store.gpu` call and `store.hold("t8")` around every footage search,
  refreshed every 20 min; a sweep timer (`rigvideo-gpuhold-sweep.timer`, every 5 min) gives a turn back after 90 min
  without a refresh. On with `RIGVIDEO_BOX_HOLD=1` in t7's `api.env`. t8's `deploy_recv.sh` also accepts
  `gpuhold take|give ID`. t7 stays held for the whole night window by `nightgpu.py`.
- **Footage judge:** the backend's local LLM client gives up connecting after 10 s, does not retry, and skips a dead
  local server for 10 min (`LLM_LOCAL_DOWN_S`), going to Groq (the night of 12-12: t8's WSL froze 03:34–10:29 IST,
  3 videos).
- t8 `rigvideo-vision-watch.timer` restarts `vision-llm` after 2 failed health checks.
- t7's night guard (`nightgpu.ours`) counts processes running from `/anchor-studio/` or `/vo_check/` as ours.
- t3 `gpu.sh writer` returns at once when the writer is already loaded ("model loaded" in its journal).
- The description fallback (the article's opening) has its markdown removed.

## v1.1.24: night run fixes (2026-12-12 01:50 IST, #35)

- An anchor story is queued for render when its voices finish after its check (`recheck_changed`; on 12-10 three
  stories waited all night).
- t3 turnstile (`t3turn.lock` in `store.gpu`): a waiting voice goes before scripts that arrive after it.
- The video description is written right after the script, in the same t3 turn, not at upload.

## v1.1.23: tick where it goes (2026-12-11 20:00 IST, #34)

- A tick box per account (YouTube, Instagram, Facebook) on the Post card; only ticked accounts get the video
  (`store.post_to`, `PUT /api/projects/{pid}/post-to`, `postTo` in every view). Defaults: 9:16 all three, anchor
  videos YouTube only.
- Post / Post all (`platform: "all"`): YouTube first if ticked, Instagram and Facebook follow in the same job; else the
  `social` job. The unlisted YouTube upload happens only if YouTube is ticked. An anchor-only video with YouTube unticked
  goes to its ticked accounts after the hour.

## v1.1.22: home page shows at once (2026-12-10 16:47 IST, #33)

- The home page renders without waiting for the desk data; the desk is fetched once at start.

## v1.1.21: home page loads fast (2026-12-10 16:40 IST, #32)

- The site's js/css/html/svg/json are gzipped; `/assets/` cached for 1 year (`immutable`), `index.html` `no-cache`,
  other files 1 day.

## v1.1.20: description fits (2026-12-10 16:27 IST, #31)

- The Post card's description box grows to show all its text, the story link included; a browser test for the
  editable post text.

## v1.1.19: description fits (2026-12-10 16:17 IST)

- **Same code as v1.1.18**, published by mistake before #31 merged. The description fix is v1.1.20.

## v1.1.18: editable post text (2026-12-10 16:13 IST, #30)

- The Post card shows the title and description, editable and saved as typed (`PUT /api/projects/{pid}/post` →
  `postText`; `post_text()` prefers it; locked once public on YouTube). Post, Post all and automatic posts use it.

## v1.1.17: slim desk (2026-12-10 15:57 IST, #29)

- Finished stories come slim on the desk (no `visuals`, `edit`, `anchorEdit`, `source.text`); the whole story loads
  when it is opened (new `GET /api/projects/{pid}`; site `loadStory` / `useWhole`).

## v1.1.16: desk loads fast (2026-12-10 15:48 IST, #28)

- `/api/desk` reads the story files once per poll (it read them again for each queued story); its JSON is gzipped
  (3 MB → ~0.55 MB).

## v1.1.15: Facebook Page (2026-12-10 14:25 IST, #27)

- A video that goes public on YouTube is posted to the "Democracy News Live" Facebook Page (`server/facebook.py`):
  9:16 of 3–90 s as a Reel (`video_reels` start / upload / finish, AI label), anything else (the 16:9 anchor videos) as
  a Page video (`graph-video` `/videos`, multipart). The site shows status, link and retry.

## v1.1.14: Instagram Reels (2026-12-10 14:00 IST, #25, #26)

- A video that goes public on YouTube is posted to `@democracynewslive` as a public Reel (`server/instagram.py`):
  caption = title + description, `is_ai_generated=true`, resumable upload via `rupload.facebook.com`, container id saved
  first so never twice. The site shows its status, link and retry. Keys in `~/.config/rigvideo/instagram.json` on t7.
- vo-vision context 49152 in the repo (`hosts/t7/vo_vision_serve.sh`; a clip check sent 32,952 tokens > 32,768 and
  looped on HTTP 400 on 12-10) (#26).

## v1.1.13: description without placeholder (2026-12-10 05:02 IST, #24)

- The description prompt names the JSON field without an example (with a `"..."` example the model returned `"..."`
  for 4 of 6 videos); summaries under 20 characters (`MIN_SUMMARY`) are not used.

## v1.1.12: writer busy limits configurable (2026-12-10 02:03 IST, #23)

- `RIGVIDEO_WRITER_FIRST_TOKEN_S` / `RIGVIDEO_WRITER_MIN_TPS` (defaults unchanged: 45 s, 6 tokens/s; t7 uses 300 / 0.5).

## v1.1.11: 9:16 full -> anchor (2026-12-09 22:48 IST, #22)

- Once tonight's 9:16 videos reach `RIGVIDEO_FORMAT_CAP`, the next stories become anchor stories
  (`worker.decide_type`, `app.vertical_full_to_anchor`).

## v1.1.10: story descriptions, per-format nightly cap (2026-12-09 22:25 IST, #20, #21)

- YouTube description = the script model's summary of the story (`worker.describe` → `ytSummary`) + "Read the full
  story: <DNL link>" (`store.post_description`; DNL's CMS maps a video to its story by that line), both formats. No
  AI-anchor lines; the AI label stays on the upload.
- `RIGVIDEO_FORMAT_CAP`: a format stops rendering at N videos tonight (`store.run_start`, `made_tonight`, `kind`,
  `capped`; `start_render` skips capped formats); the night closes when every format is there (`night_done` marker).

## v1.1.9: night window 01:00-07:00 (2026-12-09 20:16 IST, #19)

- The night window is one setting (`RIGVIDEO_RENDER_WINDOW`), and every gate, message and on-screen text follows it.
  t7 now runs 01:00–07:00 IST (owner 2026-12-09).

## v1.1.8: t7's GPU is ours alone at night (2026-12-09 18:25 IST, #18)

- In the night window t7's GPU belongs to RIG-Video only (`server/nightgpu.py`): the other teams' GPU services are
  stopped and recorded in `rigvideo-data/night_gpu/paused.json`; every 30 s any other process that opens the GPU is
  stopped; at 07:00 all are restored (an independent restore timer at 07:05 too). Off switch `RIGVIDEO_NIGHT_GPU=0`.
  Tests: 338 passed.

## v1.1.7: night watch on t8 (2026-12-08 22:45 IST, #17)

- After t7 crashed at 03:21 IST on 12-08 and stayed off until 10:00 (0 videos): t8 checks every 2 min, 23:50–07:10
  IST (t7 Windows + Linux, the API and its job loop, t7's vision model, t3, t8's vision model). t7 unreachable for
  3 checks = wake-on-LAN from t8, again every 15 min while down. t8's `vision-llm` not running = started. Everything
  else is logged to t8 `~/vision/nightwatch/log.txt`. Tests: 332 passed.

## v1.1.6: evening picks, footage search restart (2026-12-07 20:13 IST, #14, #15, #16)

- Tonight's picks are made from 17:00 IST (t3's script model, unloaded when done), so editors see them before the run.
  Remove on the Desk is for everyone and makes the picks again; the run skips removed picks; events already made into
  a story, or removed, are never picked again. The 00:00 picking stays as the fallback (#15, #16).
- A footage search that gives up stops its footage project, so the retry starts fresh (#14).
- Tests: 329 passed; night simulator faults_short 5/6.

## v1.1.5: night run reliability (2026-12-04 19:46 IST, #12, #13)

- A finished step no longer "runs" until 07:00 because a leftover child holds its output (the 12-03 night, 0 videos).
- Stuck = nothing moving for 25 min (no CPU, disk writes, log or progress; a job waiting on a lock is never judged):
  stuck once = restarted, twice = failed with the reason. No clock limits except the 07:00 window.
- Downloads capped below the stall limit; vision outages ridden out up to 15 min; a render waiting its turn goes before
  later searches.
- Night simulator (`tests/sim`): faults night 5/6 (0/6 on v1.1.4). See `docs/reliability/NIGHT_RUN_CONTRACT.md`.

## v1.1.4 (2026-12-02 19:28 IST, #11)

- No speech-to-text past 40 min on VO searches; 07:00 hard stop of our GPU work; one clip check at a time; IST stage
  times in the final video log; doctor checks the converter's onnxruntime-gpu 1.23.2.

## v1.1.3: anchor assembly fix (2026-11-30 14:04 IST, #10)

- v1.1.2 plus: an anchor render no longer crashes at assembly when a placed footage moment no longer exists after a
  re-search (the Russia FSB render, 2026-11-29); it is skipped like an uncut moment.

## v1.1.2: night-window pipeline + faster clip check (2026-11-30 13:56 IST, #1–#9)

- Same features as v1.1.0, plus two release-check fixes for t7 (#8: no `gh` CLI on the runner; #9: the secrets scan
  skips `tests/ci.sh`'s pattern list). v1.1.0 and v1.1.1 never installed.
- Night window (#6): every GPU step (script, voice, footage search, clip check, final, render, picks) runs only
  00:00–07:00 IST; the daily run starts at 00:00; daily stories go from the clip check straight into the render queue
  (no editor stop); posting stays manual; own picks added by day wait for the next run; AI rewrite is refused by day.
- Clip check (#4): direct YouTube downloads first (WARP only when refused), 8 videos at a time, frames grabbed in
  parallel.
- Desk: add your own picks; Remake/Discard (#2). CI regression gate (#1, #3, #5, #7).

## v1.1.1 (2026-11-30 13:50 IST)

- Same as v1.1.0 plus the release check fixed for t7's runner (#8). Never installed.

## v1.1.0 (2026-11-30 13:40 IST)

- The night-window pipeline, faster clip check, own picks, Remake/Discard and the CI regression gate (as in v1.1.2).
  Never installed.

## v1.0.6 (2026-11-26 21:41 IST)

- Render page for finished videos with Post, Remake and Discard (also on Review and the Desk). YouTube uploads go in
  4 MB chunks and resume after a dropped connection.

## v1.0.5 (2026-11-25 23:34 IST)

- One-night render hold that ends by itself; the release no longer starts the footage backend from the Actions job.

## v1.0.4 (2026-11-25 23:09 IST)

- Footage search: a refused caption translation sends only that video to speech-to-text instead of pausing captions
  for every video for 30 minutes.

## v1.0.3 (2026-11-25 22:40 IST)

- The landing page shows the presenters and their voice samples to signed-out visitors.

## v1.0.2 (2026-11-25 22:08 IST)

- Public link https://rigtvnews.rig360media.com (Cloudflare Tunnel service), sign-in lockout after 5 wrong passwords,
  Secure cookie on HTTPS.

## v1.0.1 (2026-11-25 18:29 IST)

- Footage search waits while it is making progress; it stops only after an hour without progress.

## v1.0.0 (2026-11-25 17:14 IST)

- First release: website + API on trijya-7, writer and voice on trijya-3, vision model on trijya-8.
