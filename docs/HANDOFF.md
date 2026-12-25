# RIG-Video: project handoff

**Last updated: v1.1.25, 2026-12-12.** What changed in each release: [`docs/CHANGELOG.md`](CHANGELOG.md).

> **Who this is for:** anyone taking over RIG-Video with no prior context, whether a person or an AI assistant. Read it
> top to bottom once; after that, each section stands on its own.
>
> **Conventions:**
> - All times are **IST** (UTC+5:30). The machines' clocks and logs are in UTC.
> - "t3", "t7" and "t8" mean the machines trijya-3, trijya-7 and trijya-8.
> - Paths starting `~` are in the Linux home directory on that machine.
>
> **Deeper detail:** this file is the map. Every part has a full reference chapter in `docs/reference/`:
> [the website](reference/site.md) · [the API, storage, writer and LLM pool](reference/api.md) ·
> [the machine jobs (`worker.py`)](reference/worker.md) · [the anchor render chain and shared pipeline](reference/anchor-and-shared-pipeline.md) ·
> [VO-only, footage search, machines and operations](reference/vo-footage-ops.md) ·
> [the night run's rules and failure list](reliability/NIGHT_RUN_CONTRACT.md) · [tests and the path to production](TESTING.md).

---

## Contents

1. [What RIG-Video is](#1-what-rig-video-is)
2. [The system at a glance](#2-the-system-at-a-glance)
3. [A day in production](#3-a-day-in-production)
4. [The life of one story, step by step](#4-the-life-of-one-story-step-by-step)
5. [How an anchor video is rendered](#5-how-an-anchor-video-is-rendered)
6. [How a voice-over (VO only) video is made](#6-how-a-voice-over-vo-only-video-is-made)
7. [The website (what editors use)](#7-the-website-what-editors-use)
8. [Data: where everything is stored](#8-data-where-everything-is-stored)
9. [The code: repository map](#9-the-code-repository-map)
10. [Runtime: interpreters, models and third-party installs](#10-runtime-interpreters-models-and-third-party-installs)
11. [Configuration and secrets](#11-configuration-and-secrets)
12. [Restarts and self-recovery](#12-restarts-and-self-recovery)
13. [Shipping changes: CI/CD and releases](#13-shipping-changes-cicd-and-releases)
14. [Operating it: runbook](#14-operating-it-runbook)
15. [Rules: always, and never](#15-rules-always-and-never)
16. [Things on the machines that are NOT RIG-Video](#16-things-on-the-machines-that-are-not-rig-video)
17. [Decisions already made](#17-decisions-already-made)
18. [Glossary](#18-glossary)

---

## 1. What RIG-Video is

RIG-Video turns news articles into short, finished news videos with almost no human work. It belongs to
**RIG 360 Media**, and its first customer is **DNL (Democracy News Live)**, a news site. Videos go to DNL's YouTube channel,
and (since v1.1.14/v1.1.15) to DNL's Instagram account and Facebook Page.

Every day it takes DNL's most important **hard-news** stories (war, conflict, disaster, deaths, democracy, unrest,
terrorism, corruption; never sports or entertainment) and does the rest itself:
- writes a script from each article;
- reads it out with a cloned news-reader voice;
- finds real footage of the event on YouTube and picks the right shots;
- builds the video;
- uploads it to YouTube **unlisted**, so it is not visible yet, for an editor to approve;
- writes the YouTube description (a short summary of the story plus the link to the full DNL story).

Editors work in a web app (the "site"). They check the footage the machine picked, swap anything wrong, and press one
button to send the video to render. The next morning they press **Post** to publish it on the accounts ticked on its
Post card (YouTube, Instagram, Facebook).

### The three video formats

| Format (code name) | What the viewer sees | Shape | Made by |
|---|---|---|---|
| **VO only** (`vo_only`) | Real footage of the event with a narrator's voice over it, word-by-word captions, a title card and scene sound effects | **9:16 vertical** (1080×1920, a YouTube Short) | `vertical/assemble916.py` (section 6) |
| **Anchor + VO** (`anchor_vo`) | An AI-generated news anchor in a studio speaks some parts on camera. The other parts are footage with the anchor's voice over it. The studio wall behind the anchor shows the story's footage. TV graphics (name tag, headline bar, ticker, logo) and the DNL outro. | **16:9** | ComfyUI (MiniMax H3 model) + `studio-app/pipeline/tools/sourcetrack/` (section 5) |
| **Anchor only** (`anchor_only`) | The anchor speaks the whole story | **16:9** | Same as anchor + VO |

The daily run starts every story as **VO only**. After the footage check, a story that would be mostly text on screen
(the event was not filmed) is switched to **Anchor + VO** automatically (section 4, step 5). With a nightly cap per
format set (`RIGVIDEO_FORMAT_CAP`; used at 10 for the first full night, 2026-12-10; not set on t7 on 2026-12-12), once tonight's 9:16 videos reach the cap the remaining daily stories
become **Anchor + VO** stories too (v1.1.11), and once both kinds reach it the night closes early (section 3).

### Who uses it

| Person | What they do |
|---|---|
| **Editors** (DNL newsroom) | Open the site, review the footage per story, press **Continue** (queue the render) and **Post**. |
| **Admin** | Same as editors, plus manages accounts (section 14). |
| **Maintainer** (you) | Keeps the three machines, the code and the releases healthy. |

---

## 2. The system at a glance

```mermaid
flowchart LR
  subgraph EXT[Outside services]
    DB[(RIG news DB<br/>Postgres, read-only)]
    YT[YouTube<br/>search + upload]
    GROQ[Groq LLM<br/>fallback only]
    WARP[Cloudflare WARP<br/>exit for YouTube downloads]
    PICS[Photo search<br/>Tavily / SerpAPI / Bing / Wikimedia]
    META[Meta Graph API<br/>Instagram Reels + Facebook Page]
  end
  subgraph T7[trijya-7  RTX 4090]
    API[rigvideo-api :8770<br/>site + API + job loop]
    W[worker.py jobs]
    FB[footage search backend :8787]
    VV[clip-checker model :11620<br/>Qwen3-VL 8B]
    CU[ComfyUI + MiniMax H3<br/>anchor renders]
    V9[9:16 tools + foley]
    WP[warp-proxy :18091]
    GR[GitHub Actions runner]
  end
  subgraph T3[trijya-3  RTX 3080 Ti]
    WR[script writer :8780<br/>Gemma 4 26B]
    VC[voice: Chatterbox]
  end
  subgraph T8[trijya-8  RTX 4070]
    VL[vision model :11610<br/>Qwen3-VL 8B]
  end
  ED((Editors' browser<br/>via Tailscale)) --> API
  API --> W
  W --> WR & VC
  W --> FB --> VL
  FB --> WP --> YT
  W --> VV
  W --> CU & V9
  W --> DB
  W --> PICS
  W -->|upload, post| YT
  W -->|post after YouTube| META
  W -. GPU hold per job .-> T3
  W -. GPU hold per search .-> T8
  WR -. down .-> GROQ
```

### The machines

All three are office Windows PCs running Linux (Ubuntu) inside **WSL2**. They talk over **Tailscale**, a private
network: every address below starts with `100.` and works only inside the tailnet. RIG-Video shares these machines with
other teams' services (section 16). **The machines belong to their owners: RIG-Video runs as a normal user and has no
admin (sudo) rights.** Who owns which GPU when is in "GPU ownership" below.

| Machine | ssh | GPU | RIG-Video's role |
|---|---|---|---|
| **trijya-7** | `trijya-7@100.72.225.89` | RTX 4090 24 GB, power-capped at 250 W by its owner | **The main box.** The website and API, every job, footage search, the clip checker, anchor renders, the final videos, YouTube upload, CI/CD. |
| **trijya-3** | `trijya-3@100.99.155.88` | RTX 3080 Ti 12 GB | The **script writer** (LLM) and the **voice** (text-to-speech). They take turns on its GPU. |
| **trijya-8** | `trijya-8@100.95.0.11` | RTX 4070 12 GB | A **vision model** the footage search uses for its language work, and the clip checker's backup. |

### Services (all `systemd --user`; "boot" = starts by itself after a restart)

| Machine | Unit / process | Port | Boot | What it is |
|---|---|---|---|---|
| t7 | `rigvideo-api.service` | 8770 | yes | The API (FastAPI/uvicorn) that also serves the built website, plus the **job loop** (section 4). |
| t7 | `rigvideo-tunnel.service` | — | yes | Cloudflare Tunnel connector: the public link https://rigtvnews.rig360media.com (section 7). Another team's own tunnel on t7 is separate; leave it alone. |
| t7 | `rigvideo-keepalive.timer` | — | yes | Every minute (`server/keepalive.sh`): starts the site or the tunnel if either is stopped, restarts the site after 5 checks without an answer, and starts `vo-vision` between 00:00 and 01:00 IST if it is off. See section 12. |
| t7 | `vo-vision.service` | 11620 | yes | llama.cpp serving **Qwen3-VL 8B Q8**, the clip checker's eyes (context 49152 since v1.1.14; 32768 overflowed on 2026-12-10). Sleeps after 10 idle minutes and wakes on the next call. |
| t7 | `warp-proxy.service` | 127.0.0.1:18091 | yes | SOCKS5 proxy out through **Cloudflare WARP**. The backup for YouTube downloads: used only when YouTube refuses the office IP. |
| t7 | `actions-runner.service` | — | yes | GitHub Actions self-hosted runner: CI and releases (section 13). |
| t7 | footage backend (`uvicorn app.main`) | 127.0.0.1:8787 | **on demand** | Footage search. The worker starts it when needed (`studio-app/pipeline/tools/footage/start_backend.sh`). |
| t7 | ComfyUI v0.38 | local | **on demand** | Anchor video generation. Started and stopped per render by `run_multi.py`. |
| t3 | `rigvideo-writer.service` | 8780 | **on demand** | llama.cpp serving **Gemma 4 26B-A4B** (the script writer). t7 runs `~/rigvideo/llm/gpu.sh writer` to load it and `gpu.sh voice` to unload it before a voice job. |
| t3 | Chatterbox | — | **on demand** | Text-to-speech. Run per job over ssh from t7: `~/anchor-studio/voice_lab/chatterbox_takes.py`. |
| t3 | `rigvideo-gpuhold-sweep.timer` | — | yes (enabled by `deploy.sh`) | Every 5 min: `~/rigvideo/llm/gpuhold.sh sweep` gives the GPU back to the other teams if a holder of ours was not refreshed for 90 min (t7 died mid-job). See "GPU ownership". |
| t8 | `vision-llm.service` | 11610 | yes | llama.cpp serving **Qwen3-VL 8B Q4**. The footage search's language model, and the backup for :11620. Sleeps after 15 idle minutes. |
| t8 | `rigvideo-gpuhold-sweep.timer` | — | yes | Same sweep as t3's, for `~/vision/gpuhold.sh`. |
| t8 | `rigvideo-vision-watch.timer` | — | yes | Every 5 min (`~/vision/vision_watch.sh`): `vision-llm` active but `/health` not answering twice in a row = restart it; logged to `~/vision/watch.log`. A frozen WSL stops this too; t7 then uses Groq (step 3). |
| t8 | `rigvideo-nightwatch.timer` | — | yes | **Night watch** (`~/vision/nightwatch.sh`, every 2 min, 23:50–07:10 IST). t7 unreachable 3 checks running = wake-on-LAN from t8 (again every 15 min); starts `vision-llm` if off; logs API/job loop/vo-vision/t3 trouble to `~/vision/nightwatch/log.txt`, last check in `status.json`. A t7 hung while powered needs a reset by hand. |

### Outside services

| Service | Used for | Where configured |
|---|---|---|
| **RIG news database** (Postgres on the RIG Hetzner box, `100.83.67.1`) | Choosing the day's stories. **Read-only user; never write to it.** | `~/.config/anchor-studio/db.env` on t7 |
| **YouTube Data API + yt-dlp** | Searching and downloading footage | footage backend (`footage.env`); `footage/ytdlp_node.sh` |
| **YouTube upload API** (DNL channel) | Upload unlisted, playlists, publish | `~/.config/anchor-studio/youtube.env` on t7 |
| **Cloudflare WARP** (free account) | Exit IP for YouTube downloads | `~/warp/` on t7 |
| **Groq** (`gpt-oss-120b`) | Language model **only when t3 or t8 is down** | `llm.env`, `footage.env` |
| **Tavily / SerpAPI / Bing News / Wikimedia** | Still pictures for a story | `search.env` |
| **Meta Graph API** (Instagram `@democracynewslive`, Facebook Page "Democracy News Live") | Posting Reels and Page videos after YouTube | `~/.config/rigvideo/instagram.json` on t7 (section 11) |
| **Cloudflare Tunnel** | The public link https://rigtvnews.rig360media.com | `~/.config/rigvideo/tunnel.token` on t7 |

X (Twitter) is **not** connected: it has no free API since February 2026 (pay per post) and the owner's rule is no
money spending, so posting to X stays manual.

### GPU ownership (who may use which GPU, when)

The GPUs are shared with other teams. The rules (owner decisions 2026-12-09 and 2026-12-12):

| Machine | When it is RIG-Video's | How | Code |
|---|---|---|---|
| **t7** | The whole night window (live 01:00–07:00 IST) | At the window start the API stops the other teams' GPU services on t7 (`collect-ollama`, `ollama-robin`, `mesh-llm`, `pt-worker-box-gpu`, `ask-reranker`, `collect-vision-llm`, the `collect-video-worker` timer) and records them in `rigvideo-data/night_gpu/paused.json`. Every 30 s any other process that opens the GPU is stopped. A process counts as ours if it runs in `rigvideo-api.service` or `vo-vision.service`, or (v1.1.25) if its command line contains `/anchor-studio/` or `/vo_check/` (so a step started by hand over ssh is not killed). At 07:00 everything recorded is started again (`gpu.py restore`; an independent timer at 07:05 too). Off switch: `RIGVIDEO_NIGHT_GPU=0`. | `server/nightgpu.py` |
| **t3** | Only while one of our t3 model jobs runs: every `store.gpu` call (script + description, voice, selection, AI rewrite). The render's appearance masters (Rubber Band on t3's CPU) take no hold | t7 runs `~/rigvideo/llm/gpuhold.sh take <id>` on t3 over ssh. The first holder stops the units listed in `gpuhold.units` (t3: `collect-bc-process.service`); the last `give` starts again exactly the units that were stopped. A job that runs long refreshes its turn every 20 min; the sweep timer gives a turn back after 90 min without a refresh. | `store.hold("t3")`, `hosts/shared/gpuhold.sh`, `hosts/t3/gpuhold.units` |
| **t8** | Only while one of our footage searches runs (`step_search`, `step_keyword`) | The same, over the deploy key: t8's forced command `deploy_recv.sh` also accepts `gpuhold take` or `gpuhold give` with an id. Units: `robin-main-ollama`, `robin-embed-ollama`, `collect-ollama`, `mesh-llm`. `vision-llm` is ours and is never stopped. | `store.hold("t8")`, `hosts/t8/vision/gpuhold.units` |

The t3/t8 holds are switched on by `RIGVIDEO_BOX_HOLD=1` in t7's `api.env` (live since v1.1.25). A box that cannot be
reached never fails our job: the take/give calls ignore errors. Check a box's hold with `~/rigvideo/llm/gpuhold.sh
status` (t3) or `~/vision/gpuhold.sh status` (t8); the log is `~/.rigvideo-hold/log`.

---

## 3. A day in production

The night window is one setting, `RIGVIDEO_RENDER_WINDOW` (code default `00:00-07:00`). **Live on t7 it is
`01:00-07:00`** (owner 2026-12-09). Below, "window start" means 01:00 on the live system.

| IST | What happens | Where | Who |
|---|---|---|---|
| 00:00, only if the 17:00 picks are missing (retried every 30 min until it works) | **Selection.** The day's 10 hard-news stories and 10 reserves are chosen from the RIG news DB. Result: `rigvideo-data/selection/<date>.json`. | t7 + t3 (LLM) | machine |
| 17:00 | **Tonight's picks** (`worker.py selection`, t3's script model, then unloaded). Editors see them on the Desk and can remove (for everyone; the picks are made again without it) or add stories until 00:00. Events already made into a story, or removed, are never picked again. | t7, t3 | machine |
| 00:00 | **Daily run** starts once the selection is done: each of the 10 picks (and the desk's own picks) becomes a 1-minute VO-only story. Its steps wait for the window start, then it writes, voices, searches, checks and queues its own render (section 4). No editor stop. | t7, t3, t8 | machine |
| window start–07:00 | **t7's GPU is RIG-Video's alone** (`server/nightgpu.py`, see "GPU ownership" in section 2). **t3 and t8 are ours per job** (v1.1.25): their other teams' GPU services are stopped while one of our jobs runs there, and started again when our last job there ends. | t7, t3, t8 | machine |
| window start–07:00 | **Night window.** Every GPU step runs only now: script and description, voice (t3), footage search and vision (t7, t8), clip check, final video and renders (t7). The render queue runs one story at a time (sections 5 and 6). A step asked for by day waits for the window. No anchor render starts after `RIGVIDEO_LAST_ANCHOR_START` (06:00; it would not finish), a VO final still can. At 07:00 whatever is still at work is stopped (`app.stop_by_day`): a render goes back to the queue, any other step waits for the next window, the footage backend is stopped and paused GPU tenants are restored. Clip checks run one at a time (`check.lock`). | t3, t7, t8 | machine |
| during the window | **Nightly cap per format** (v1.1.10, `RIGVIDEO_FORMAT_CAP`; not set on t7 on 2026-12-12, so no cap): a kind ("vertical" = VO only, "anchor" = both anchor formats) that has made that many final videos since tonight's window start renders no more tonight; once 9:16 is full the next daily stories become anchor stories (v1.1.11). When both kinds are full the API writes `rigvideo-data/night_done` (holding tonight's start time): the window counts as closed for the rest of the night, so the next monitor pass stops our work and gives t7's GPU back. Unset or 0 = no cap. | t7 | machine |
| after each render | **Upload** to YouTube as *unlisted*, into the *Awaiting approval* playlist, if YouTube is ticked on the story's Post card (the default). The description was written with the script. | t7 → YouTube | machine |
| ~07:00 | t7 restarts every day (its owner's setting). Everything starts again by itself (section 12). | t7 | — |
| 07:30 | `doctor` health check (section 13). | t7 | machine |
| through the day | **Editors** review the finished videos (Remake sends one back to Review). Nothing runs on the GPUs by day: an editor's own changes (new story, approve, re-voice, search again, AI rewrite) wait for the night. | site | editors |
| any time after its render | Editors press **Post** (or **Post all** on the Desk). The video goes public on its ticked accounts: YouTube (public, into DNL's *Video Bulletin* playlist) first, then Instagram (Reel) and Facebook (Page Reel or Page video) in the same job. Defaults: a 9:16 video goes to all three, an anchor video to YouTube only. | site → YouTube, Meta | editors |
| render + 60 min | An **anchor-only** video goes public by itself if nobody posted it sooner (to its ticked accounts). | t7 | machine |
| 23:30 | `doctor` health check before the render window. | t7 | machine |

Editors can also make a story by hand at any time (Desk → *New video*: paste a link or text, or upload a file). Its steps
wait for the night window like everything else; an editor's own story still stops for **Approve script** and **Continue**.

---

## 4. The life of one story, step by step

Everything a story is lives in one folder: `~/anchor-studio/rigvideo-data/projects/<story id>/`, mainly
`project.json` (section 8). The API never does heavy work itself. Each step is a separate process,
`worker.py <job> <story id>`, started by the API or by the previous step. The website polls the API every few
seconds and shows each job's progress line.

```mermaid
flowchart TD
  S[Selection<br/>select_stories.py] --> D[Daily run 00:00<br/>app.daily_start]
  N[Editor: New video] --> P
  D --> P[project.json created<br/>format vo_only]
  P --> WRT[1. write<br/>Gemma on t3]
  WRT --> V[2. voice<br/>Chatterbox on t3]
  WRT --> SR[3. search<br/>footage backend t7 + t8 LLM]
  SR --> CK[4. check<br/>vo_pick.py, Qwen3-VL t7]
  V --> CK
  CK --> TD{5. type decision<br/>text share ≤ 35%?}
  TD -- yes --> VO[stays VO only]
  TD -- no --> AN[switched to Anchor + VO:<br/>write again, voice, search, check]
  VO --> E[6. Editor reviews footage page<br/>presses Continue]
  AN --> E
  E --> Q[render queue]
  Q -->|night window| R[7. render<br/>VO: assemble916 / anchor: ComfyUI H3 + assembly]
  R --> U[8. upload unlisted<br/>Awaiting approval]
  U --> PO[9. Post → public<br/>YouTube, then Instagram + Facebook]
```

### The job loop (`server/app.py`, `monitor()`)

The job loop is a thread inside the API that wakes every 4 seconds. Each time it:
- **reaps jobs:** finds jobs whose process has gone. A job cut off by a restart starts again by itself (section 12).
- **runs the render queue** (`start_render`): inside the render window, if no render is running, it starts the oldest queued one. It skips a format that has reached tonight's cap (`store.capped`), and anchor renders after `RIGVIDEO_LAST_ANCHOR_START` (06:00). A story marked rendering with no render process goes back to waiting.
- **night duties:** at the window start and every 30 s, `nightgpu.claim()` (t7's GPU is ours); every minute the `watchdog` (a night job with nothing moving for `RIGVIDEO_STALL_MIN` = 25 min is stopped and started again once, then failed with the reason), `retry_daily` (a failed daily step is started once more 10 min later), and, with a format cap set, `vertical_full_to_anchor` (9:16 full: daily 9:16 stories not yet made become anchor stories). When every format is at its cap it writes `night_done`.
- **day duties:** outside the window, every minute, `stop_by_day` (stops our GPU work, see section 3) and `nightgpu.release()`.
- **runs the selection:** if today's selection file does not exist, it runs `worker.py selection`, at most once every 30 minutes.
- **makes tonight's picks:** from 17:00 IST (`RIGVIDEO_PICKS_AT`), into `selection/<tonight's date>.json`; again at once when an editor removes or brings back a pick before the run (`selection/repick`).
- **starts the daily run:** once a day, as soon as the day's selection exists (00:00, skipping removed picks; a marker file `rigvideo-data/daily/<date>.json`).
- **posts automatically** (`auto_post`): uploads finished videos unlisted when YouTube is ticked, and publishes anchor-only ones after an hour (step 9).

### Step 0: selection (`worker.py selection` → `studio-app/pipeline/orchestrator/select_stories.py`)
- Reads candidate stories from the RIG news DB (read-only), groups reports of the same event, and keeps only hard news (category list plus
  regex rules; sports and entertainment are dropped). It scores events by coverage (at least 8 distinct outlets for a pick),
  freshness and type, and picks **10 + 10 reserves** with diversity caps. An LLM labels and groups the stories (the t3 writer; Groq if t3 is down).
- Output: `selection/<date>.json`, the Desk's "Tonight's picks".

### Step 0b: the daily run (`app.daily_start`)
- For each of the 10 main picks (not the reserves) and the desk's own picks for that day, it creates a project: format `vo_only`, 60 s, source = the article text, owner = the first admin of the `dnl` workspace (an own pick: the editor who added it), flags `_autoApprove` and `_daily`.
- It then starts **write**. Every GPU step waits for the night window (`worker.wait_for_night`, `store.in_window`): `write`, `voice`, `search`, `keyword`, `check`, `final`. `selection` waits for `store.picks_open` instead (from 17:00, and in the window). By day the job shows "Waiting for the night run".
- **No editor stop** (2026-11-30): after the clip check decides the type (VO only, or an anchor), `worker.queue_daily` puts the story in the render queue by itself, once, if every voice is ready (and, VO only, the edit). A story with a failed voice or check waits for an editor. Posting stays the editor's.

### Step 1: write (`worker.step_write` → `server/writer.py`)
- **Model:** Gemma 4 26B on t3, through `store.gpu("writer")`, which takes the t3 GPU hold (section 2) and runs `~/rigvideo/llm/gpu.sh writer` on t3 to load it. `gpu.sh writer` returns at once when the writer unit is active and its journal since it started says "model loaded" (v1.1.25; the old one-token probe queued behind a running script and timed out). Requests to t3 queue on a lock. A busy t3 is retried for daily stories (10 × 3 min); an editor's own story fails fast with "busy, try later".
- **Busy limits:** `writer.ask` gives up as "busy" when the first token takes longer than `RIGVIDEO_WRITER_FIRST_TOKEN_S` (default 45 s) or the speed falls under `RIGVIDEO_WRITER_MIN_TPS` (default 6 tokens/s). Live t7 sets 300 and 0.5 (v1.1.12): a t3 shared with other teams can read prompts at ~20 tokens/s for hours.
- **t3 turns** (v1.1.24): scripts share t3 (shared lock `t3gpu.lock`), a voice needs it alone (exclusive). A waiting voice holds the turnstile `t3turn.lock`, so scripts that arrive after it wait; scripts already running finish first.
- **VO only:** the article becomes **beats**. Each beat has the line to speak, what picture should show, its own YouTube search line, and whether it is event footage or archive. The writer also outputs the date the pictured event happened and one "event" search line for the whole story.
- **Anchor formats:** the script is split into **anchor parts** (`a1, a2…`, spoken on camera) and **VO parts** (`v1, v2…`, footage). Writing also produces the lower-third headline and kicker, the ticker lines, and up to 6 facts.
- **Code checks, not another LLM:** section order and count, the length within ±10%, and names and numbers that must appear in the article. Anything the article does not say gets one rewrite. Up to 3 tries; the best try is kept.
- **Description** (v1.1.10, moved here in v1.1.24): right after the script, in the same t3 turn, `worker.describe` asks the same model for 2–3 plain sentences (40–60 words) on what happened, saved as `ytSummary`. An answer under 20 characters (`MIN_SUMMARY`, v1.1.13) or an error is logged and not used; `store.post_description` then falls back to the article's first two sentences with markdown removed (v1.1.25). The YouTube description is that summary plus a blank line and `Read the full story: <DNL link>`; **DNL's CMS maps a video to its story by that line**, so keep it.
- A daily story's script is **approved by itself**; an editor's own story waits for **Approve script**. Approval starts **voice** and **search** in parallel.

### Step 2: voice (`worker.step_voice`)
- `store.gpu("voice")` (exclusive, ahead of later scripts; holds t3) unloads the writer on t3, so t3's GPU holds one model at a time. Chatterbox then makes **3 takes per part**
  with the story's anchor's cloned voice (reference audio in `anchor_registry/voices/`, not in git).
- **Numbers are written out for speech:** "2026" is read "twenty twenty-six", and "%" is read "per cent".
- **Best take:** chosen by word accuracy (faster-whisper transcribes each take on the CPU) and, for anchor parts, by how well it fills whole video shots.
- **Re-voicing:** the editor types what should change, for example "slower", "more serious", "Lipetsk is LEE-petsk" or "pause before the last line"; `worker.asked()` turns it into settings.
- The anchor's speaking pace is learned from every take (`rigvideo-data/calibration.json`); the writer uses it to size lines.

### Step 3: footage search (`worker.step_search`)
- **Backend:** the vendored *footage search backend* (`footage/`, "Live Cutter") on t7:8787. It searches YouTube with the Data API plus yt-dlp, reads captions (or transcribes with Whisper if captions are refused), and uses an LLM (Qwen3-VL on t8:11610; Groq fallback) to find the **moments** in each video that match the text. Each moment gets a relevance score.
- **t8 hold:** every search and keyword job holds t8 for its whole run (`store.hold("t8")`, section 2).
- **A dead t8 costs seconds, not hours** (v1.1.25, `footage/backend/app/core/groq_pool.py`): the local LLM client gives up connecting after 10 s and does not retry; after one connection error or timeout the local server is skipped for `LLM_LOCAL_DOWN_S` (600 s) and calls go to Groq. Before this, t8's WSL froze 03:34–10:29 IST on 2026-12-12 and every judge call waited 600 s × 3 tries: only 3 videos that night.
- **VO only:** one footage project per beat. The search lines are:
  - the beat's line, filtered to videos uploaded no earlier than 3 days before the event (`after:YYYY-MM-DD`);
  - on the first event beat, also the whole-event line;
  - each line asks for up to 10 videos (`limit:10`).
  - If a beat finds fewer than 2 videos, its rare names are re-spelled the way found titles spell them (articles misspell), and it searches again.
- **Anchor formats:** one footage project per VO part. Each found video is downloaded whole (≤720p, ≤20 min, no live streams). Its moments are cut into clips only when an editor places them (the `cut` job; `clean_shots.py` splits shots and rejects presenters, graphics, maps and vertical video). The story's **picture pool** is searched once (`orchestrator/assets.story_pictures`: captioned news photos naming the story) and shared out per part.
- **YouTube blocking:** the office IP is blocked by YouTube ("Sign in to confirm you're not a bot"). Every download goes through `footage/ytdlp_node.sh`: direct first, and through the WARP proxy only when YouTube refuses and the tunnel answers; Node 22 for YouTube's JavaScript checks. If YouTube still refuses, the job stops with a clear message and writes `rigvideo-data/youtube_blocked`.

### Step 4: clip check (`worker.step_check` → `studio-app/pipeline/tools/footage/vo/vo_pick.py`)
- **When:** after the voices exist (their exact length and word timings decide the cuts).
- **What it does:** downloads every found video at 480p (cache `~/vo_check/cache`) and runs six steps:
  1. **gate:** split into camera shots and drop repeats;
  2. **rank:** SigLIP-2 matches each beat's line and wanted picture against every shot;
  3. **pick:** Qwen3-VL on t7:11620 (t8:11610 if t7's is down) sees the top candidates side by side and chooses 1–3 shots in order, rejecting unusable kinds (presenter, studio, promo, maps, text cards);
  4. **assemble:** fills each beat's exact length, cutting on the voice's phrase breaks; a beat short of footage gets the story's own pictures;
  5. **review:** one look at the finished edit swaps misfits;
  6. **enforce:** no repeats too close together.
  It also suggests a **scene sound** per shot: a foley prompt, or none for static scenes.
- **Output:** the **edit**, which shots play under each beat, when and for how long.
  - `p["edit"]` for VO only.
  - `p["anchorEdit"]` for anchor + VO: the shots for the VO parts. Assembly uses it wherever an editor placed nothing.
- **Machine safety:** the check holds the shared `search.lock`, so it never runs beside a render.

### Step 5: type decision (daily stories only, once; `worker.decide_type`)
If more than 35% of the edit is text on screen (documents, social posts), or a beat runs short of pictures, the event
was not really filmed. The story is then switched to **Anchor + VO** (`store.switched`): it is written again with anchor parts,
then voiced, searched and checked again. The reason is recorded and shown to editors. Editors can also switch the
format by hand.
- **9:16 full** (v1.1.11): if tonight's 9:16 videos have reached `RIGVIDEO_FORMAT_CAP`, a story that would stay VO only
  gets an anchor too ("Daily run: tonight's 9:16 target is reached: given an anchor."). The monitor does the same for
  daily 9:16 stories already decided but not made yet (`app.vertical_full_to_anchor`), except one with a job at work or
  a render running.
- **Queueing** (`worker.queue_daily`): a daily story goes into the render queue by itself once its type is decided, its
  check for that type is done and every voice is ready. An anchor story whose voices finish after its check is queued
  by the voice job (`recheck_changed`, v1.1.24; on 2026-12-10 three stories waited all night for this).

### Step 6: the editor (site)
- **VO only, footage page:** the editor plays the edit, swaps shots for other candidates, removes or reorders them, adjusts the **Sound** prompt, and checks a beat again.
- **Anchor formats, Visuals page:** per part, the editor sees keywords, found videos and moments, photos, and their own uploads, and places what plays.
- **Continue** (`POST /api/projects/<id>/render`) puts the story in the **render queue**. Outside the window it shows "Starts at <window start> IST".

### Step 7: render (`worker.step_render`)
VO only → section 6. Anchor formats → section 5. One render at a time, only in the render window.

### Step 8: upload (job loop → `worker.step_post … upload`)
When a render is done, the video uploads to the DNL YouTube channel **unlisted** and is added to the
**Awaiting approval** playlist (`orchestrator/publish.py`), with the title and description from `app.post_text` (the
editor's own Post-card text if saved, else the headline and `store.post_description`). The YouTube video id is saved
immediately, so a retry never uploads twice. This happens only if YouTube is ticked on the Post card (the default for
both formats).

### Step 9: post
- **Accounts per story** (v1.1.23, `store.post_to`): the Post card has a tick box per account. Untouched, a 9:16 video
  goes to YouTube, Instagram and Facebook, an anchor (16:9) video to YouTube only. Saved as `postTo` by
  `PUT /api/projects/<id>/post-to`. An account the video is already public on cannot be unticked.
- **Title and description** (v1.1.18): shown on the Post card, editable, saved as typed (`PUT /api/projects/<id>/post`
  → `postText`). Post, Post all and the automatic posts use it. Locked once the video is public on YouTube.
- **Post** / **Post all** (site; `platform: "all"`): if YouTube is ticked and not yet public, the `post youtube` job
  makes it **public**, moves it to the **Video Bulletin** playlist and out of *Awaiting approval* (updating the text
  first if it changed), then in the same job posts to the ticked ones of Instagram and Facebook (`worker.post_social`).
  If YouTube is unticked (or already public), the `post social` job posts to Instagram and Facebook straight away.
  DNL's CMS *Approve* has the same effect on YouTube only.
- **Instagram** (v1.1.14, `server/instagram.py`): a public **Reel** on `@democracynewslive`, caption = title + blank line
  + description (cut to 2200 characters), `is_ai_generated=true` (Meta's AI label). Made in three calls: create a
  container (`upload_type=resumable`) and send the file to `rupload.facebook.com`; wait until Instagram has processed it
  (up to 10 min); publish. The container id is saved before publishing, so a retry never posts twice; a container older
  than 23 h is made again (Instagram drops it after 24 h).
- **Facebook** (v1.1.15, `server/facebook.py`): the DNL Page. A 9:16 video of 3–90 s goes up as a **Page Reel**
  (`video_reels` start, file to `rupload.facebook.com`, finish with `video_state=PUBLISHED` and `is_ai_generated`);
  anything else (the 16:9 anchor videos) as a **Page video** (one multipart request to `graph-video.facebook.com/.../videos`).
  The video id is saved once the file is sent, so a retry never sends it again.
- Each of Instagram and Facebook fails on its own: one failing never undoes YouTube or the other, and its error shows on
  the Post card with a **Post to … again** button (which posts that one account). Meta's limits: Instagram 100 posts per
  24 h, Facebook Reels 30 per 24 h.
- An **anchor-only** video is posted by itself 60 minutes after its render (`RIGVIDEO_AUTO_PUBLISH_MIN`): YouTube goes
  public (then its ticked social accounts); with YouTube unticked, its ticked accounts get it after the same hour.
- VO-only videos are uploaded as **Shorts** (9:16); anchor videos as normal videos (16:9).

---

## 5. How an anchor video is rendered

**Entry:** `worker.step_render` (anchor formats). Output: `media/final.mp4` (16:9). About **8 minutes of GPU per anchor
appearance**, with 3 appearances in a typical story.

1. **Appearance masters** (`prepare_render`): on **t3** (its ffmpeg has Rubber Band), `make_appearances.py` +
   `make_master.py` time-fit each anchor part's chosen take, keeping pitch and stretching at most ±9%. Each part then fills whole
   **328-frame shots** exactly (24 fps; 39 frames of context overlap between shots). Each anchor part is its own
   *appearance*, rendered **independently** from a fresh seed and never chained to another.
2. **ComfyUI jobs** (`build_st.py` → `build_main.py`, recipe **"t8k"**): per appearance, a *seed* job and a *chain* job for further shots, both
   on the speed path (`--turbo-seed`: 8 steps with the Acc-8Step LoRA, FirstBlockCache + sparse attention). The workflows come from
   `studio-app/pipeline/templates/*.json`. The anchor's face (`anchor_face_<id>.png` or `anchor_id_<id>.png`, from `anchor_registry/frames/`) and the chain's fixed reference `anchor_ref_v12.png` are read from ComfyUI's `input/` folder; the studio plate
   from `bg_options/`, and the voice is locked to the master audio (*source_track*: the anchor lip-syncs to our TTS voice;
   H3 does not invent a voice).
3. **GPU run** (`run_multi.py`):
   - Waits for any footage search or check to finish (`search.lock`).
   - **Pauses other teams' GPU services on t7** (`orchestrator/gpu.py`: `ollama-robin`, `pt-worker-box-gpu`, `collect-ollama`, `vo-vision`) only if something holds the GPU, and schedules a separate systemd timer that restores them 5 h later no matter what.
   - Starts ComfyUI once, renders every appearance, then kills ComfyUI and restores the services.
   - The anchor's pictures must already be in `~/anchor-studio/repos/ComfyUI-v038/input/`. **`deploy.sh` does not copy them, nor `comfy_nodes/`:** a new anchor's face and any custom-node change are copied there by hand.
4. **Lip-sync check** (`lipsync_check.py`): if the mouth lags the voice by more than 2 frames, the render is **held** and an
   editor decides.
5. **Assembly** (`worker.step_assemble` → `assemble_story.py`):
   - **VO parts:** the editor's placed footage, else the clip checker's picks (`anchorEdit`), downloaded at source quality, laid under the voice.
   - **The studio wall** behind the anchor plays **the last footage shot the viewer saw before that anchor part**. The opening anchor part shows the first shot that follows it. `colorlock.py` + `wall_comp.py` composite it onto the wall.
   - **Graphics** (`studio-app/lt_remotion`, a Node/Remotion package): anchor name tag (first appearance only), headline lower third, ticker, location, logo. These appear only over anchor shots, never over footage.
   - The **DNL outro** closes the video. The whole mix ends at −14 LUFS.

---

## 6. How a voice-over (VO only) video is made

**Entry:** `worker.render_vo` → `step_final` → `vertical/assemble916.py <project dir> <work dir> <project.json>`.
Output: `media/final_916.mp4` (1080×1920, 24 fps). There is no GPU hold; foley runs with model offload if the GPU is busy.

For each cut in the edit:
1. **Download at source quality.** The range is downloaded at up to 1080p, with 4 s spare each side (`assemble916.download`). If YouTube refuses, it falls back to the checker's 480p copy, and that cut is marked "low".
2. **Reframe to vertical** (`vertical/vconv.py`). It uses five open models: TransNetV2 for cuts, RF-DETR for people and objects, YuNet for faces, UNISAL for saliency, and RapidOCR for text. Per shot it picks one layout:
   - **LOCKED**: a steady crop;
   - **TRACK**: the crop follows the subject, smoothly;
   - **FIT**: the whole frame over a blurred copy;
   - **PASS**: the shot is already vertical;
   - **SPLIT**: two people far apart, stacked;
   - **SWEEP**: a still with a slow push-in.
   Text cut by the crop edge is blurred.
3. **Crop check** (`vertical/cropcheck.py`): the vision model compares the original and vertical frames at the shot's key moment. If what the shot was picked for is lost, the cut is redone as FIT. Text shots always use FIT.
4. **Sound** (`vertical/sound916.py`): shots with a sound prompt get scene sound from **HunyuanVideo-Foley XL** (`~/foley` on t7). It sits 12 dB under the voice for loud scenes and 24 dB for quiet ones. The first sound leads in 1.5 s before the voice, and there are up to 2 "sound-ups" at beat boundaries. Nothing comes from the source clips' own audio, and there is **no music**.
5. **Graphics** (`vertical/gfx916.py`): word-synced captions, the headline title card at the start, and quote cards. No credits. Burned in with libass.
6. One encode joins the shots under the beat voices and normalises loudness.

The final video is rebuilt automatically whenever the edit or a picked voice changes (`store.final_fp`).

**`OPENBLAS_NUM_THREADS=1` must stay in t7's `api.env`** (it is not in git; the workers inherit it). Without it numpy's
OpenBLAS threads spun under load and the "Mixing and captions" stage hung (2026-12-10); with it the mix takes ~8 s.

---

## 7. The website (what editors use)

React + Vite + TypeScript (`web/`). It is built into `~/anchor-studio/rigvideo/dist` and served by the API.

- **Public link (editors): https://rigtvnews.rig360media.com.** A Cloudflare Tunnel named **Rigtvnews** in the org's
  Cloudflare account (Networking → Tunnels) carries it to t7. `rigvideo-tunnel.service` (t7, starts on boot) runs the
  connector with the token in `~/.config/rigvideo/tunnel.token`. In Cloudflare the tunnel has one published-application
  route, `rigtvnews.rig360media.com` → `http://100.72.225.89:8770`. **It must not say `localhost`:** the API listens only on
  the Tailscale address, and `localhost` gives a 502. Cloudflare made the DNS record (a CNAME to the tunnel) itself.
- **Inside the office network:** http://100.72.225.89:8770 (Tailscale only). **Use this one in the office.** From the
  office's Airtel line Cloudflare routes `rig360media.com` through Paris, so the public link is slow there; that is the
  route, not our server.
- **Speed** (v1.1.16–v1.1.22): `/api/*` JSON and the site's `.js/.css/.html/.svg/.json` files are gzipped (not
  `/files/`: video must stay seekable). The built code under `/assets/` (file names carry a content hash) is cached by
  the browser for a year (`immutable`), `index.html` is `no-cache` (a release shows at once), other files one day.
  The desk reads every story file once per poll, and finished stories come **slim** (no `visuals`, `edit`, `anchorEdit`,
  `source.text`); the site fetches the whole story with `GET /api/projects/<id>` when it is opened. The landing page
  renders before the first desk answer.
- **Sign-in protection:** everything needs an account except the site's own files (landing and sign-in pages),
  `POST /api/login`, `POST /api/logout`, `GET /api/health`, `GET /api/anchors` (the presenters on the landing page) and
  `GET /anchor-media/<id>/face.jpg|voice.mp3` (their portrait and voice sample; `frame.jpg` needs sign-in). Story files
  (`/files/...`) always need sign-in.
  Five wrong passwords in 15 minutes lock that email and that address for 15 minutes (`app.login`; in memory, so a
  restart clears it). The session cookie is marked Secure when the visit is over HTTPS. The site talks only to `/api/*`, `/files/*` and
`/anchor-media/*`. For local development, `npm run dev` in `web/` proxies those paths to the API (`RIGVIDEO_API` picks another one).

| Page | Path | What it is for |
|---|---|---|
| Landing | `/` | The public face of the product (scroll story). |
| Sign in | `/signin` | Email + password. There is no sign-up yet; accounts are made by an admin (section 14). |
| **Desk** | `/desk` | Home. New video (link, text or file), Tonight's picks (+ Add your own), In progress, Needs you, Just finished, Ready to post, **Post all** (each to its ticked accounts). |
| **Script** | `/story/<id>/script` | Script per format, anchor choice, lower third, ticker, facts, AI *Rewrite* ("what should change?"), **Approve script**. |
| **Visuals** | `/story/<id>/visuals` | VO only: **the edit** (per beat: cuts, swap, remove, reorder, *Sound*, *Check again*). Anchor formats: per part keywords, found videos and moments, photos, uploads, maps, placement. Type chip and switch. **Continue** queues the render. |
| **Review** | `/story/<id>/review` | Play the story. Per part: listen and *Make a new take* with a note. Extras (outro). The final video. Queue position. **Post card**: title and description (editable, saved as typed), a tick box per account (YouTube, Instagram, Facebook) with each one's state and link, **Post to …**. |
| Library | `/library` | Finished videos: download, *Make another from this*. |
| Anchors | `/anchors` | The 10 AI anchors, their regions and pace. |
| Settings | `/settings` | Defaults and connected accounts. |

**Workspaces:** one, `dnl`. The daily run's stories belong to the first `dnl` admin.

**Anchors** (`studio-app/anchor_registry/registry.json`): 10 anchors are ready.
- Each has a face (`frames/`), a voice reference (`voices/`, not in git), regions it covers (`affinity`), and a measured pace.
- A story gets the first ready anchor whose region matches the story's country (`app.pick_anchor`).
- `rohit` is still being added (status `onboarding`) and is not offered.

**API:** all routes are in `server/app.py`; the full list is in [reference/api.md, section 2](reference/api.md#2-api-reference)
(`/api/login`, `/api/desk`, `/api/projects/...` for create, read one, save, approve, switch, retry, revoice, rewrite,
keywords, moments, uploads, maps, render, final, post text, post-to ticks, post, cancel, move up, remake, archive;
`/api/picks`, `/api/post-all`, `/api/daily/start`, `/api/health`, `/api/anchors`). `tests/test_routes.py` fails the
suite when a route is added without being listed there as public or signed-in.

---

## 8. Data: where everything is stored

There is no database. Everything is **JSON files and media on t7** under `~/anchor-studio/rigvideo-data/` (env `STUDIO_DATA`).
Every read-modify-write of a project holds a file lock, so the API and the workers never overwrite each other.

| Path | What |
|---|---|
| `projects/<id>/project.json` | One story (shape: `web/src/data/types.ts`; keys starting `_` are server-only). See the fields below. |
| `projects/<id>/log.txt` | That story's step log (every job's output). **First place to look when something fails.** |
| `projects/<id>/voice/` | Voice takes |
| `projects/<id>/media/` | Pictures, clips, edit previews, `final_916.mp4` (VO), `final.mp4` (anchor), posters |
| `projects/<id>/check/`, `check_anchor/` | Clip checker input and output (`edit.json`) |
| `projects/<id>/final916/` | VO final build work folder (`build.json`: how each cut was made) |
| `projects/<id>/render/` | Anchor render: appearances, ComfyUI outputs, `assembly/` |
| `selection/<date>.json` | That day's picks (with the full scoring audit). `selection/log.txt` = selection log. |
| `daily/<date>.json` | Marker: the daily run started, and which stories it made |
| `users.json` | Accounts (scrypt password hashes), mode 600 |
| `session.key` | Signs sign-in sessions (made on first start) |
| `prefs/<user>.json` | Per-user defaults and hidden picks |
| `calibration.json` | Learned speaking pace per anchor |
| `*.lock` | `search.lock` (searches and checks shared; render exclusive), `check.lock` (one clip check at a time), `voice.lock`, `t3gpu.lock` (scripts shared, voice exclusive), `t3turn.lock` (a waiting voice goes before later scripts), `writer.lock` |
| `night_gpu/paused.json` | What `nightgpu` stopped on t7 tonight (restored at 07:00) |
| `night_done` | Written when every format reached `RIGVIDEO_FORMAT_CAP`; holds tonight's window start. While it matches tonight, the window counts as closed. |
| `render_hold_until` | Optional one-night render hold (section 14) |
| `demo.json` | The demo switch: `start` and `until` (section 14) |
| `removed_picks/<ws>.json`, `selection/repick` | Picks removed by editors (for everyone); "make the picks again" marker |
| `footage_backend.log`, `youtube_blocked` | Footage backend start log; last YouTube refusal |

Other data on t7: `~/vo_check/cache/` (480p copies for the checker), `~/anchor-studio/footage/data/` (footage backend).
On t3: `~/anchor-studio/studio/<id>/` (voice jobs). On t3 and t8: `~/.rigvideo-hold/` (GPU hold: `holders/`, `paused`,
`log`). On t8: `~/vision/nightwatch/log.txt`, `~/vision/watch.log`.

**Main `project.json` fields:**

| Field | Meaning |
|---|---|
| `id`, `headline`, `createdAt` | Identity |
| `format` | `vo_only`, `anchor_vo` or `anchor_only` |
| `stage` | `script`, `visuals`, `review` or `done` |
| `source` | The article: `{kind: link\|text\|file, url, text}` |
| `targetSeconds` | Asked length |
| `anchorId` | The anchor |
| `versions[format]` | The parts or beats: `{id, kind: anchor\|vo, text, voice: {state, takes, pick}, picture, search, cls}` |
| `visuals[part]` | Search results per part: `{keywords, found, photos, uploads, maps, placed}` |
| `edit` / `anchorEdit` | The clip checker's edit, with the editor's changes |
| `lt`, `ticker`, `facts` | On-screen graphics text (anchor formats) |
| `render` | `{state: queued\|rendering\|assembling\|done\|failed\|held, percent, heldReason}` |
| `final` | `{state, video, poster, seconds, fp, builtAt}` (`builtAt` counts it toward tonight's format cap) |
| `posts.youtube` | `{videoId, url, state: uploading\|awaiting\|posting\|posted\|failed, title, description, queued, sent, autoAt, auto, error}` |
| `posts.instagram` | `{state: posting\|posted\|failed, containerId, containerAt, mediaId, url, title, description, error}` |
| `posts.facebook` | `{state: posting\|posted\|failed, videoId, kind: reel\|video, sent, url, title, description, error}` |
| `postTo` | Ticked accounts `{youtube, instagram, facebook: bool}`; absent = defaults (9:16 all three, anchor YouTube only). The API adds the effective value to every view. |
| `postText` | The editor's title and description from the Post card `{title, description, by, at}` |
| `ytSummary` | The script model's description of the story (step 1) |
| `_oldPosts` | Post records of an earlier video of this story, kept by Remake |
| `_jobs[job]` | Running or failed jobs: `{state, progress, note, error, os_pid, resumes}` |
| `_daily`, `_pick`, `formatWhy` | Daily-run origin and the reason for its format |
| `_autoQueued` | A daily story already put in the render queue by itself (only once) |

---

## 9. The code: repository map

Repository: **https://github.com/RIG-360-MEDIA/rig-video** (public; contains no secrets).
`main` is what the next release installs. The folder layout mirrors where each part runs:

```
rig-video/
├── server/                         -> t7 ~/anchor-studio/rigvideo/server
│   ├── app.py          API + job loop (monitor, watchdog, 07:00 stop) + posting routes + website hosting (FastAPI)
│   ├── worker.py       every machine job: write, voice, search, check, cut, final, render, post, selection
│   ├── store.py        project storage, locks, accounts, sessions, render window, format switch, format caps,
│   │                   t3/t8 GPU holds (hold), post accounts (post_to) and description (post_description)
│   ├── writer.py       script prompts, JSON schemas, code checks; talks to the writer model
│   ├── nightgpu.py     t7's GPU is ours in the night window (claim / release)
│   ├── instagram.py    Instagram Reels (Graph API; keys file, never in git)
│   └── facebook.py     Facebook Page Reels and Page videos (same keys file)
├── web/                            -> built into t7 ~/anchor-studio/rigvideo/dist
│   ├── src/pages/      Landing, SignIn, Desk, Script, Visuals, VoEdit, Review, Library, Anchors, Settings
│   ├── src/data/       types.ts (the Project shape), store.ts (API client)
│   └── DESIGN.md      the design system
├── studio-app/                     -> t7 ~/anchor-studio/studio-app
│   ├── pipeline/
│   │   ├── orchestrator/  select_stories (picks), llm (LLM pool), assets (story pictures), publish + youtube_auth
│   │   │                  (YouTube), gpu (pause/restore other teams' GPU services), comfy (ComfyUI client),
│   │   │                  post (wall + graphics), common (paths, env)
│   │   ├── build_main.py + templates/   ComfyUI workflow builder for the anchor (recipe t8k)
│   │   ├── comfy_nodes/                  our ComfyUI custom nodes (installed into ComfyUI's custom_nodes)
│   │   └── tools/
│   │       ├── sourcetrack/   anchor render chain: make_appearances, make_master, build_st, run_multi,
│   │       │                  lipsync_check, assemble_story (+ assemble_hybrid / assemble_novo helpers)
│   │       ├── footage/       start_backend.sh (starts the footage backend), clean_shots.py (labels anchor
│   │       │                  footage cuts), vo/vo_pick.py (THE clip checker)
│   │       ├── voice_lab/chatterbox_takes.py   -> t3 ~/anchor-studio/voice_lab (voice takes)
│   │       ├── new_anchors/runlib.py           GPU helpers used by run_multi
│   │       └── colorlock.py, wall_comp.py      studio-wall compositing
│   ├── anchor_registry/  registry.json + frames/ (faces). Voices and videos are not in git.
│   └── lt_remotion/      TV graphics package (Node/Remotion). node_modules is not in git (npm ci).
├── vertical/                       -> t7 ~/anchor-studio/vertical   9:16 final: assemble916, vconv, cropcheck,
│                                                                  sound916, gfx916
├── footage/                        -> t7 ~/anchor-studio/repos/social_verifier
│   ├── backend/        footage search backend (vendored, see footage/UPSTREAM.md)
│   └── ytdlp_node.sh   the yt-dlp wrapper EVERY YouTube download uses (Node 22; direct, WARP if refused)
├── hosts/
│   ├── shared/ gpuhold.sh (the per-job GPU hold; installed on t3 and t8)
│   ├── t7/  systemd units (rigvideo-api, rigvideo-tunnel, vo-vision, warp-proxy, actions-runner), vo_vision_serve.sh,
│   │        requirements/*.txt (exact package lists of the 4 Python environments)
│   ├── t3/  gpu.sh (writer/voice switch), gpuhold.units, systemd/ (rigvideo-writer, rigvideo-gpuhold-sweep),
│   │        setup_writer.sh, setup_voice.sh, chatterbox-requirements.txt
│   └── t8/  systemd/ (vision-llm, rigvideo-nightwatch, rigvideo-vision-watch, rigvideo-gpuhold-sweep),
│            vision/ (vision_serve.sh, deploy_recv.sh = deploy receiver + gpuhold, nightwatch.sh, vision_watch.sh,
│            gpuhold.units)
├── deploy/   check.sh (the release gate on t7), deploy.sh (install a release on t7/t3/t8)
├── ops/      doctor.py (is everything up?)
├── config/   env.example.md (every secret file and variable, by name only)
├── db/       migrations/ (versioned, each with an undo; db/README.md)
├── tests/    the regression suite (pytest + Playwright browser journeys), ci.sh, sim/ (the night simulator)
├── .github/workflows/   tests.yml (the PR gate on GitHub's runners), release.yml (deploy), doctor.yml (daily health)
└── docs/     this file; CHANGELOG.md; TESTING.md; reference/ (deep chapters per part); reliability/ (night run
              contract); design/ (checker criteria, script rulebook, recipe notes)
```

**Which Python runs what (on t7):**

| Code | Interpreter |
|---|---|
| `server/app.py` | `~/anchor-studio/rigvideo-api-venv/bin/python` (FastAPI, uvicorn) |
| `server/worker.py` and every render tool | `~/.cache/anchor-tools/bin/python` (`TOOLS_PY`) |
| `vo_pick.py` (clip checker) | `~/anchor-studio/vertical/.venv/bin/python` (torch, SigLIP-2, RapidOCR) |
| footage backend | `~/anchor-studio/repos/social_verifier/.venv/bin/python` |

All are Python 3.12. The exact package lists are in `hosts/t7/requirements/`.

Some module docstrings still say "TEST" or name an older machine (for example `chatterbox_takes.py` says t8). The code
is what runs: these files are the live path, as listed above.

---

## 10. Runtime: interpreters, models and third-party installs

These are **not in git** because of size. They exist on the machines. To rebuild a machine, reinstall these, then run a
release (section 13).

| What | Where | Size / version |
|---|---|---|
| **ComfyUI** | t7 `~/anchor-studio/repos/ComfyUI-v038` | comfyanonymous/ComfyUI @20ca544 (v0.38) |
| ComfyUI custom nodes | `…/custom_nodes/` | ComfyUI-KJNodes @d3cfe21, ComfyUI-MiniMaxH3-Contex-Loop @93d6bf1, ComfyUI-MiniMaxH3-FirstBlockCache @f7a2712, ComfyUI-VideoHelperSuite @4d907be, our `h3_sparse_override` |
| **MiniMax H3 models** | `…/models/` (52 GB) | `minimax_h3_ref2va_pruned_int8_convrot` (unet), `qwen3vl_32b_minimax_h3_int8_convrot` (text encoder), `minimax_h3_video_vae_fp16`, `minimax_h3_audio_vae_fp32`, LoRAs `MiniMax-H3-Ref2VA-Acc-8Step_pruned_comfy`, `minimax_h3_ref2v_turbo_4step_v0.1` |
| ComfyUI input pictures | `…/input/` | `anchor_face_<id>.png` per anchor + the studio plate. **A render fails if an anchor's pictures are missing here.** |
| Anchor voices and videos | t7 `~/anchor-studio/studio-app/anchor_registry/{voices,videos}` | ~45 MB |
| Studio plate, DNL outro | t7 `~/anchor-studio/studio-app/{bg_options, DNL Outro.mp4}` | 26 MB |
| lt_remotion Node modules | t7 `~/anchor-studio/studio-app/lt_remotion/node_modules` | `npm ci` from the lockfile; Node from `~/.nvm` |
| Clip-checker model | t7 `~/vo_check/models` (Qwen3-VL-8B-Instruct Q8_0 + mmproj F16) + `~/vo_check/src` (llama.cpp @0fb8f15, sm_89) | 10 GB |
| 9:16 models | t7 `~/anchor-studio/vertical/models` (YuNet, UNISAL); TransNetV2, RF-DETR and SigLIP-2 come from pip/HF caches | 85 MB + caches |
| Foley | t7 `~/foley/HunyuanVideo-Foley` (Tencent-Hunyuan @df7b005) + `~/foley/weights` (XL) | 8 GB |
| ffmpeg (shared build) | t7 `~/anchor-studio/repos/ffmpeg-shared/current/bin` (BtbN GPL shared). The static ffmpeg in `~/.local/bin` crashes on network input. | — |
| Node 22 | t7 `~/.nvm/versions/node/v22.23.5` | yt-dlp needs it for YouTube's JS checks; CI builds the site with it |
| YouTube PO-token server | t7 `~/anchor-studio/repos/bgutil-ytdlp-pot-provider` (runs on Node 20, `~/.nvm/versions/node/v20.20.2`, localhost:4416) | Started by `start_backend.sh` with the footage backend; gives caption downloads the token YouTube's own player sends |
| WARP | t7 `~/warp/` (`wgcf`, `wireproxy`, account + WireGuard profile) | free Cloudflare account |
| **Writer model** | t3 `~/rigvideo/llm/models/gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf` + `~/rigvideo/llm/llama.cpp` | 16 GB; rebuild with `hosts/t3/setup_writer.sh` |
| **Chatterbox** | t3 `~/anchor-studio/repos/chatterbox/.venv` + `~/anchor-studio/models/chatterbox` | 3 GB; rebuild with `hosts/t3/setup_voice.sh` |
| **Vision model** | t8 `~/vision/models` (Ollama's Qwen3-VL 8B Q4_K_M blobs) + `~/vision/llamacpp` (llama.cpp @0fb8f15 with CUDA libs) | 7 GB |

---

## 11. Configuration and secrets

**Secrets are never in git.** They live in files with mode 600 on the machines. `config/env.example.md` lists every file
and variable by name. In short (t7):

| File | Holds |
|---|---|
| `~/.config/rigvideo/api.env` | `RIGVIDEO_WRITER_KEY` (shared with t3's `~/rigvideo/llm/api.key`), `RIGVIDEO_DAILY_AUTO=1`, and the live settings below |
| `~/.config/anchor-studio/db.env` | `ANALYTICS_DB_URL` (RIG DB, read-only user) |
| `~/.config/anchor-studio/youtube.env` | DNL channel OAuth (`YT_CLIENT_ID/SECRET/REFRESH_TOKEN`) + playlist ids. Made once with `orchestrator/youtube_auth.py`. |
| `~/.config/anchor-studio/footage.env` | Footage backend: Groq keys, YouTube Data API key, Google CSE |
| `~/.config/anchor-studio/llm.env` | Groq keys (fallback pool) |
| `~/.config/anchor-studio/search.env` | Tavily, SerpAPI |
| `~/.config/anchor-studio/footage-auth` | Footage backend login password |
| `~/.config/rigvideo/tunnel.token` | Cloudflare Tunnel token for the public link (from the tunnel's page in Cloudflare; rotate there and replace this file) |
| `~/.config/rigvideo/instagram.json` (mode 600; path = `RIGVIDEO_INSTAGRAM`) | Instagram and Facebook keys: `user_id` (the Instagram business account), `page_id` (the Facebook Page "Democracy News Live"), `host` (`graph.facebook.com` = Facebook Login), `token` (a Page access token, which does not expire), `"facebook": true` (Facebook posting on). No file = Instagram not connected; no `facebook` flag or `page_id` = Facebook not connected. Check it with `python3 instagram.py` and `python3 facebook.py` in `~/anchor-studio/rigvideo/server` (they print the account name and the token's permissions, never the token). |
| `~/warp/*` | WARP account and WireGuard key |
| `~/.ssh/to_trijya3`, `rigvideo_deploy_t8` | Keys from t7 to t3 (general) and to t8 (forced to `~/vision/deploy_recv.sh`: `deploy`, or `gpuhold take\|give <id>`) |

**The Meta app.** Posting uses the Meta app **"DNL RIG Video Publisher"** (app id 1802345111892068), in development mode
with no app review, made on Rohit Gandhi's Facebook account. Route: Facebook Login → the Page "Democracy News Live"
(page id 669922016550815) → its linked Instagram business account (user id 17841405721751885). Permissions granted:
`pages_show_list`, `business_management`, `instagram_basic`, `instagram_content_publish`, `pages_read_engagement`,
`pages_manage_posts`. A new token needs that account's owner to log in and consent; the token itself is only ever in
the keys file.

**Settings** (defaults in code; set in `api.env` to change):

| Setting | Default | Meaning |
|---|---|---|
| `RIGVIDEO_RENDER_WINDOW` | `00:00-07:00` (live on t7: `01:00-07:00`, user 2026-12-09) | The night window: every GPU step (script, voice, search, check, final, render) runs only in it; t7's GPU is ours alone in it (nightgpu). Every message on screen and from the API reads it (`store.window()`, desk `nightWindow`) |
| `RIGVIDEO_LAST_ANCHOR_START` | `06:00` (live: `06:00`) | No anchor render starts after this (it takes ~40 min) |
| `RIGVIDEO_FORMAT_CAP` | unset = no cap (live: unset; it was `10` on the night of 2026-12-10) | Final videos per kind (9:16 / anchor) per night; see section 3 |
| `RIGVIDEO_BOX_HOLD` | unset = off (live: `1`) | t3/t8 GPU hold per job (section 2) |
| `RIGVIDEO_WRITER_FIRST_TOKEN_S`, `RIGVIDEO_WRITER_MIN_TPS` | `45`, `6` (live: `300`, `0.5`) | When the writer counts as busy (section 4, step 1) |
| `OPENBLAS_NUM_THREADS` | unset (live: `1`) | Must be 1 on t7 (section 6) |
| `RIGVIDEO_NIGHT_GPU` | `1` | `0` = do not take t7's GPU at night |
| `RIGVIDEO_STALL_MIN` | `25` | Watchdog: minutes with nothing moving before a night job counts as stuck |
| `RIGVIDEO_DL_TIMEOUT` | `900` | Per-download limit (seconds) in the worker |
| `RIGVIDEO_PICKS_AT` | `17:00` | When tonight's picks are made |
| `RIGVIDEO_DAILY_AUTO` | `1` in `api.env` (off if unset) | Daily run on (it starts when the day's selection exists, at 00:00) |
| `RIGVIDEO_AUTO_PUBLISH_MIN` | `60` | Anchor-only goes public this long after its render |
| `RIGVIDEO_AUTO_RESUME` | `2` | Times a job cut off by a restart starts again by itself |
| `RIGVIDEO_PUBLISH_PRIVACY` | `public` | What Post sets |
| `RIGVIDEO_INSTAGRAM` | `~/.config/rigvideo/instagram.json` | Where the Meta keys file is |
| `RIGVIDEO_T8_HOST`, `RIGVIDEO_T8_KEY` | `trijya-8@100.95.0.11`, `~/.ssh/rigvideo_deploy_t8` | How the t8 hold reaches t8 |
| `LLM_LOCAL_DOWN_S` (footage backend) | `600` | How long a local LLM that did not answer is skipped for Groq |

The "live" values were read from t7's `api.env` on 2026-12-12 (v1.1.25); check that file for the current ones.

The language model pool is `LLM_PROVIDERS` in `hosts/t7/systemd/rigvideo-api.service`: the t3 writer first, Groq after.

---

## 12. Restarts and self-recovery

The machines restart on their own; t7, for example, restarts daily at about 07:00. Nobody needs to do anything:

1. **WSL boots with Windows.** A Windows scheduled task belongs to each machine's owner.
2. **systemd starts every *enabled* user unit**, because "linger" is on for the user (section 2 shows which are enabled).
3. **The job loop recovers cut-off work** within seconds of the API starting:
   - a job whose process vanished starts again by itself, up to `RIGVIDEO_AUTO_RESUME` (2) times;
   - the footage search resumes its footage projects; the other steps start that job again from its beginning (an anchor render rebuilds its appearances from scratch);
   - a cut-off **render** goes back into the queue and waits for the render window;
   - a cut-off **YouTube post** is *not* repeated by itself, because it could upload twice. It shows as failed with "Post again".
   - After 2 restarts, a job is left failed with "Try again" for an editor.
4. **GPU services paused for a render** come back by themselves: they are enabled units, and a backup timer restores them.
   Services paused by a t3/t8 hold come back when our last job there gives its turn back, or at the latest 90 min after
   the last refresh (the sweep timer), so a t7 that dies mid-job never keeps another team's service stopped.
   t7's night pause (`nightgpu`) is undone at 07:00 by the API, and by an independent timer at 07:05.
5. **The daily run** still starts if the machine was down at 00:00, as soon as the API is up again. Jobs waiting for the night window are started again by the restart recovery and wait again.
6. **`doctor`** runs at 07:30 and 23:30 and fails loudly if anything above is not true.

`deploy.sh` enables every boot unit on each release. If someone disables one by hand, the next `doctor` run fails and
says which.

**The site is kept up by itself (v1.1.26, owner 2026-12-22).** Other GPU jobs on t7 stopped `rigvideo-api`, blocked it
with a systemd drop-in (`zz-*-hold.conf`, an `ExecCondition` on a `GPU_HOLD` file) and did not start it again: 2026-12-11,
12-16 to 12-20 (five nights lost) and 12-22. Now:
- `rigvideo-api.service.d/zzz-rigvideo-always.conf` is read after their drop-ins and empties the condition for the site
  only. Their files and their holds on every other service, `vo-vision` included, are untouched.
- `rigvideo-keepalive.timer` starts the site and the tunnel within about a minute if they are stopped.
- **To stop the site on purpose:** `touch ~/.config/rigvideo/keepalive.off`, then stop it. Remove the file afterwards.
- A job still using t7's GPU at the window start (01:00) is stopped by the night guard, hold or not, because the site is up.
- Not covered: t7 or its WSL being off, Tailscale or Cloudflare being down, or someone disabling the timer.

---

## 13. Shipping changes: CI/CD and releases

**Read [`docs/TESTING.md`](TESTING.md) first.** In short:

1. **Branch.** Work on a branch; every push runs that branch's tests on GitHub.
2. **Pull request into `main`.** CI on GitHub's own runners runs **main's** regression suite against the new code,
   then the PR's own tests:
   - about 300 API, logic and flow test functions (more cases with parameters);
   - 16 browser journeys;
   - static checks and database migrations.

   The workflow file and the tests come from `main`, so a PR cannot change the tests that judge it.
3. **Merge.** The ruleset on `main` allows merging only when every check passes and the branch is up to date. Nobody can
   push straight to `main` or force-push.
4. **Release.** Publish a Release `vX.Y.Z` on `main`. The release job installs it only if that commit passed the tests
   on GitHub. It then runs `deploy/deploy.sh` (t3, t8, t7), checks `/api/health`, and rolls back by itself if that
   check fails.

- **Runner:** a self-hosted GitHub Actions runner on t7 (`~/actions-runner`, unit `actions-runner.service`). It runs
  only `release` and `doctor`. **No pull request or branch code runs on t7.**
- **`deploy/check.sh`** runs on t7 before every install. It covers: secrets, Python compiles with t7's Python, shell
  syntax, and the site build that deploy copies.
- **`deploy.sh <tag>`:**
  - backs up t7's code to `~/.local/state/rig-video/backups/` (the last 20);
  - installs t3, t8 and t7;
  - enables the boot units;
  - restarts only what changed (`KillMode=process` keeps running jobs alive).
- **`doctor`** runs `ops/doctor.py` at 07:30 and 23:30 daily.

**Release gotcha.** Publish a Release only after `main`'s three checks (`static checks`, `python tests`,
`browser tests`) have passed **on the merged commit**. A release published earlier is refused by `release.yml`
("has not passed on GitHub; it is not installed"); when the checks are green, re-run it: Actions → `release` → *Run
workflow* with the tag. (v1.1.19 was published by mistake before #31 merged; it is the same code as v1.1.18.)

Every release is listed with its notes in [`docs/CHANGELOG.md`](CHANGELOG.md); add a line there with each release.

**Database changes** are versioned migrations in `db/migrations/` with an undo for each (`db/README.md`). Never change a
database by hand.

**To roll back:**
- Usually: Actions → `release` → *Run workflow* → enter the older tag.
- If the API itself is broken: untar the newest `~/.local/state/rig-video/backups/*.tgz` over `$HOME` on t7, then run
  `systemctl --user restart rigvideo-api`.

`deploy.sh` only adds and updates files on the machines and never deletes. Media, models and `node_modules` there
are left untouched.

---

## 14. Operating it: runbook

**Everyday commands (on t7, `ssh trijya-7@100.72.225.89`):**

```bash
python3 ~/actions-runner/_work/rig-video/rig-video/ops/doctor.py        # everything up? (or GitHub: Actions -> doctor -> Run)
systemctl --user status rigvideo-api vo-vision warp-proxy actions-runner
journalctl --user -u rigvideo-api -f                                    # API + job loop
tail -f ~/anchor-studio/rigvideo-data/projects/<id>/log.txt             # one story, every step
curl -s http://100.72.225.89:8770/api/health                            # which release is live
```

**Add an account, or reset a password:**

```bash
cd ~/anchor-studio/rigvideo/server
~/anchor-studio/rigvideo-api-venv/bin/python store.py adduser <email> "<Name>" <admin|editor> dnl
# then type the password and press Enter. The same email again = replace that account (password reset).
```

**Is the night going well?** (on t7)

```bash
journalctl --user -u rigvideo-api --since -8h | grep -E "night done|9:16 full|queue:|retry|watchdog|07:00"   # journal times are UTC
ls ~/anchor-studio/rigvideo-data/night_gpu/ ; cat ~/anchor-studio/rigvideo-data/night_done 2>/dev/null
ssh -i ~/.ssh/to_trijya3 trijya-3@100.99.155.88 '~/rigvideo/llm/gpuhold.sh status'   # t3 hold: holders and paused units
```

On t8 (`ssh trijya-8@100.95.0.11`): `~/vision/gpuhold.sh status`, `tail ~/vision/watch.log ~/vision/nightwatch/log.txt`.

**Check the Instagram / Facebook keys** (prints the account name and the token's permissions, never the token):

```bash
cd ~/anchor-studio/rigvideo/server && python3 instagram.py && python3 facebook.py
```

**Hold renders for one night (nothing starts at the window start until you say), and lift the hold:**

```bash
echo 2026-11-27T07:00:00+05:30 > ~/anchor-studio/rigvideo-data/render_hold_until   # held until that time; ends by itself
rm ~/anchor-studio/rigvideo-data/render_hold_until                                  # lift it: queued renders start (inside the window)
```

While it is on, stories an editor sends to render wait in the queue ("Renders are on hold tonight"). No restart needed.

**Demo by day (record the site working):** stories made by hand while it is on run at once, script to final video, and
go first in the render queue, whatever the hour, `night_done` or a render hold. Older stories and the daily run keep
waiting. It ends by itself (a demo story still at work then goes back to waiting for the night).

```bash
cd ~/anchor-studio/rigvideo/server && STUDIO_DATA=~/anchor-studio/rigvideo-data python3 store.py demo 240   # on for 240 min; again = longer
cd ~/anchor-studio/rigvideo/server && STUDIO_DATA=~/anchor-studio/rigvideo-data python3 store.py demo off
```

It frees no GPU on t7 (nightgpu claims t7 only in the night window): stop the other users of t7's card by hand first, with
their owner's word. t3 and t8 are held per job as usual. A finished video still uploads to YouTube unlisted by itself, and
an anchor-only one goes public after 60 minutes.

**Start the daily run for chosen picks by hand:** Desk → Today's picks, or `POST /api/daily/start {"pickIds": [...]}`
while signed in.

| Symptom | What it means / what to do |
|---|---|
| Searches find 0 videos; checks download nothing; "YouTube is refusing our searches" | YouTube blocks the office IP (t3, t7 and t8 share it). Downloads must go through WARP. Check `systemctl --user status warp-proxy`, then `curl -x socks5h://127.0.0.1:18091 -o /dev/null -w '%{http_code}' https://www.youtube.com/generate_204` must print `204`. Restart `warp-proxy` if not. **Never start a second wireproxy on the same WARP key**; the two connections clash and both hang. |
| Downloads crawl or fail with "Sign in to confirm you're not a bot"; yt-dlp warns "n challenge solving failed"; the clip check finds 0 shots and stories are given an anchor | YouTube changed its player and our yt-dlp can no longer solve its challenge (2026-11-25, player `b485e332`). Update it in the footage environment: `~/.local/bin/uv pip install --python ~/anchor-studio/repos/social_verifier/.venv/bin/python -U "yt-dlp[default]" yt-dlp-ejs`, check with `ytdlp_node.sh -v --simulate <video URL>` (no `[jsc]` error), then save the versions in `hosts/t7/requirements/footage.txt`. Re-run the clip check on stories it hit. |
| No picks today | `rigvideo-data/selection/log.txt`. The DB is reached over Tailscale; `db.env` holds the read-only URL. |
| "The script writer is busy" | t3 is shared with other teams. Daily stories wait and retry by themselves; an editor tries again later. If it happens all night, check that `RIGVIDEO_BOX_HOLD=1` and the writer limits (section 11) are in `api.env`, and `gpuhold.sh status` on t3. |
| Site down after a restart; `rigvideo-api` not running | It should come back within about a minute (section 12). If not: `systemctl --user status rigvideo-keepalive.timer`, `ls ~/.config/rigvideo/keepalive.off`, `journalctl --user -u rigvideo-keepalive -n 20`. |
| Site slow from the office | Use http://100.72.225.89:8770. From the office's Airtel line Cloudflare sends `rig360media.com` through Paris. |
| Searches crawl at night, renders wait, few videos | t8 may be frozen (2026-12-12: t8's WSL froze 03:34–10:29 IST, 3 videos). Since v1.1.25 the footage backend moves to Groq after one 10 s connect failure, for 10 min at a time, and t8's `rigvideo-vision-watch.timer` restarts a hung `vision-llm`. A frozen WSL itself needs its owner (or a Windows-side restart). |
| Instagram post failed: `ProcessingFailedError` | Open issue (2026-12-11): Instagram's resumable upload (`rupload`) sometimes refuses a video with this non-retriable error. Press **Post to Instagram again** later. Proposed fix, **not built**: fall back to `video_url` (Meta fetches the file from a one-time link) and show Instagram's real error text. |
| Instagram/Facebook not shown on the Post card | Not connected on t7: the keys file is missing or unreadable, or (Facebook) it lacks `"facebook": true` / `page_id`. Run the key check above. |
| t7 disk nearly full (doctor: "t7 data disk free" under 40 GB) | 2026-12-12 it was 98% full. Safe to clear: duplicate H3 models in `repos/ComfyUI/models/_h3dl`, the old footage cache, `~/rigsim`, `rigvideo-data-test`, `vertical/out*`, `nuremberg-vertical`. **Keep:** `repos/ComfyUI-v038` (the live render install), `repos/ComfyUI`'s non-H3 models (the Rohit clone tools in `anchor-studio/enh` use them), `~/tts` (voice models), and every `anchor-studio/rohit_voice_1128/KEEP_*` folder (never delete). |
| A story says "Interrupted" | It was cut off by restarts more than twice. Press *Try again* on the site. |
| Render failed: "pictures are missing" | The anchor's face is not in t7 `~/anchor-studio/repos/ComfyUI-v038/input/`. |
| Render **held**: lips out of step | The lip-sync check failed. Watch it on Review, then render again. |
| "Part vN has no pictures" | An anchor story's VO part has nothing placed and no checker picks. Place footage on Visuals, or check again. |
| Video not on YouTube after a render | `posts.youtube` in `project.json`, and the job loop log. `youtube.env` must be present on t7. |
| Something else | The story's `log.txt` shows the full traceback of the step that failed. |

---

## 15. Rules: always, and never

**Never:**
1. **Never write to the RIG news database.** It is the source DNL's site is built from; RIG-Video has a read-only user and uses it only for story selection. Never change anything on the RIG Hetzner box.
2. **Never commit secrets.** The repo is **public**. Keys live in `~/.config/...` on the machines. `check` scans every push, but don't rely on it.
3. **Never stop, restart or reconfigure other teams' services** (section 16). The *only* exceptions are the agreed GPU
   pauses, which the code does and undoes by itself: t7 for the night window (`nightgpu.py`), t3 and t8 per job
   (`gpuhold.sh`), and the pause around an anchor render (`orchestrator/gpu.py`). Never remove another team's systemd
   drop-in or hold file without asking them.
4. **Never change the machines' hardware, driver, power or OS settings.** You have no sudo and must not need it. The 4090's 250 W cap is the owner's setting.
5. **Never use the GPUs outside the night window** (`RIGVIDEO_RENDER_WINDOW`, live 01:00–07:00 IST). Other teams use them during the day.
6. **Never make a video public without an editor.** Everything uploads unlisted first; only Post (or DNL's CMS Approve) publishes, and only to the accounts ticked on the Post card. The one exception is anchor-only, after 60 minutes.
   Never post a test to the live Instagram or Facebook account without the owner's go.
7. **Never run two wireproxy (WARP) processes on the same key.**
8. **Never use the old DNL daily anchor pipeline's script writer or QC** (`~/anchor-studio/app`, "anchor-daily") for RIG-Video. RIG-Video has its own writer (`server/writer.py`).
9. **Never select soft news.** Hard news only (section 4, step 0).
10. **Never delete `anchor-studio/rohit_voice_1128/KEEP_*`, `~/tts`, or `repos/ComfyUI-v038`** on t7 when freeing disk (section 14).
11. **Never write a token or key into the repo, an issue or a chat**, including the Meta Page token and the Cloudflare tunnel token. The repo is public.
12. **Never spend money** on an API or service without the owner's go (this is why X stays manual).
13. **Never change the anchor render recipe casually.** The recipe (`build_main.py` "t8k"), the 328-frame shots, the fixed vetted seeds and "each appearance renders on its own" were found by long testing. Wrong seeds cause visible drift in the last shot.

**Always:**
1. **Ship through a pull request and a release** (section 13, `docs/TESTING.md`): every change comes with tests, and the full suite passes on the PR. Don't copy files onto the machines by hand; the next release would overwrite them anyway.
2. **Keep the main path working before adding fallbacks.** For example, the t3 writer is the path and Groq only covers t3 being down; the t7 vision model is the path and t8 is its backup.
3. **Report times in IST.** Logs are UTC.
4. **Diagnose the cause before acting.** Every step writes its reason to the story's `log.txt`.
5. **Treat footage honestly.** Footage must be of the actual event (or clearly archive). Pictures are judged at their real resolution. Logos and burned-in captions are cropped or covered, never shown as ours.

---

## 16. Things on the machines that are NOT RIG-Video

Do not touch these; they belong to other teams or older projects.

| Machine | What | Notes |
|---|---|---|
| t7 | `ollama-robin`, `collect-ollama`, `mesh-llm`, `pt-worker-box-gpu`, `pt-gpu-guard`, `pt-health`, `collect-video-worker`, `ask-reranker`, `ask-searxng`, `collect-vision-llm` | Other teams (ROBIN, Collect, Pranav-Tools, Ask). The GPU ones are stopped in our night window and restored at 07:00 (section 2, GPU ownership). |
| t7 | `~/anchor-studio/enh`, `~/anchor-studio/rohit_voice_1128` (with its `KEEP_*` folders), `~/tts`, `repos/ComfyUI` (its non-H3 models) | The Rohit Gandhi clone work (voice and likeness), not RIG-Video's daily path. Keep them. |
| t7 | Windows side (ssh alias `t7-win`, port 2200, user `Admin`) | The owner's Windows. Windows Update was set on 2026-12-12 (owner approved): active hours 23:00–17:00, `ExcludeWUDriversInQualityUpdate=1`, `NoAutoRebootWithLoggedOnUsers=1`; the old settings are backed up in `C:\Users\Admin\wu-backup-20261212`. |
| t7 | `~/anchor-studio/app`, `~/anchor-studio/studio`, `~/anchor-studio/studio-data` | The older DNL daily anchor pipeline and the old Anchor Studio. RIG-Video does not use them. |
| t7 | `~/anchor-studio/rigvideo-test`, units `rigvideo-api-test-*` | An old test instance of RIG-Video (port 8771). It is not production; it can be removed (`rigvideo-data-test` was deleted on 2026-12-12). |
| t7 | Everything in `~/anchor-studio/repos/` except `ComfyUI-v038`, `social_verifier`, `ffmpeg-shared` and `bgutil-ytdlp-pot-provider` | Older experiments. RIG-Video renders only with `ComfyUI-v038` and voices only with Chatterbox on t3. |
| t3 | `ollama`, `nas-connector`, RIG broadcast ASR, `collect-*` | Other teams. `collect-bc-process` is stopped while one of our t3 jobs runs (gpuhold). t3 shared with Collect's ASR is the night's slowest point (scripts 15–60 min contended against ~3 min free, 2026-12-10). |
| t8 | `robin-*`, `rae-voice`, `collect-*`, `mesh-llm`, `rig-ollama-fwd`, `anchor-studio-web` (:8760, the old Anchor Studio, view only), `trijya-booking` | Other teams / old project. `robin-main-ollama`, `robin-embed-ollama`, `collect-ollama` and `mesh-llm` are stopped while one of our footage searches runs (gpuhold). |

---

## 17. Decisions already made

These were decided with the project owner. Change them only with the owner's agreement.

| Topic | Decision |
|---|---|
| Story choice | Hard news only; 10 a day + 10 reserves; from the RIG DB (read-only) |
| Script model | Gemma 4 26B (thinking off) on t3. Chosen in a blind test for the fewest invented facts; checked by code, not by a second model. |
| Voice | Chatterbox with a cloned voice per anchor, 3 takes, best by word accuracy. Kept as is (2026-11-24). |
| Daily flow | Starts VO only at 00:00; the footage check decides whether a story needs an anchor; the story queues its own render (no editor stop); every GPU step runs only in the night window; editors press Post. |
| Render window | One setting; 01:00–07:00 IST live since 2026-12-09 (code default 00:00–07:00) |
| GPUs | t7 is ours alone for the whole window (2026-12-09); t3 and t8 are ours only while one of our jobs runs there (2026-12-12) |
| Format cap | Optional per-format nightly cap; once 9:16 is full the rest become anchor stories (2026-12-09) |
| Posting | Upload unlisted into *Awaiting approval*; **Post** = public + *Video Bulletin*, then Instagram and Facebook. Ticks per account; defaults: 9:16 to all three, anchor to YouTube only (2026-12-11). Anchor-only auto-posts after 60 min. |
| Description | 2–3 sentence summary by the script model + "Read the full story: <link>" (the CMS's mapping line); no AI-anchor lines in it; the AI label rides on the upload (`containsSyntheticMedia`) and Meta's `is_ai_generated` (2026-12-09) |
| X (Twitter) | Manual: no free API, no money spending |
| VO video sound | Voice + scene foley only on shots that make sound; **no music**; nothing from the source clips' audio |
| VO graphics | Captions, title card, quote cards; **no credits** |
| Anchor video end | The DNL outro |
| Anchor wall | Plays the last footage shot shown before that anchor part |
| Vertical footage | Usable; it goes in with a blurred fill |
| Footage sources | Footage of the event from any source is usable if logos and captions can be cropped or covered |
| YouTube access | Downloads via Cloudflare WARP from t7. The Mac is never part of production. |
| Accounts | Made by an admin; no public sign-up yet |

---

## 18. Glossary

| Term | Meaning |
|---|---|
| **Story / project** | One video being made; one folder in `rigvideo-data/projects/` |
| **Beat** | VO only: one spoken line plus the pictures under it (`b1, b2…`) |
| **Part / section** | Anchor formats: an anchor part (`a1…`, on camera) or a VO part (`v1…`, footage) |
| **Appearance** | One continuous on-camera anchor part, rendered on its own |
| **Take** | One voice recording of a line (3 are made; the best is picked) |
| **Moment** | A time range in a found YouTube video that matches the text |
| **Cut** | One shot placed in the edit, with a start and a length |
| **The edit** | Which cuts play under each beat (made by the clip checker; editable) |
| **Clip checker** | `vo_pick.py`: looks at every found shot and builds the edit |
| **Footage backend** | The YouTube search service on t7:8787 (`footage/`) |
| **Render window / night window** | `RIGVIDEO_RENDER_WINDOW` (live 01:00–07:00 IST): when every GPU step runs |
| **GPU hold / pause** | Stopping other teams' GPU services while we use a GPU, restored afterwards: t7 for the night (`nightgpu`), t3/t8 per job (`gpuhold.sh`), t7 around an anchor render (`gpu.py`) |
| **Format cap** | `RIGVIDEO_FORMAT_CAP`: final videos per kind (9:16, anchor) per night |
| **Post card** | The Review page's posting box: title, description, a tick box per account, Post |
| **Reel** | Instagram's / Facebook's vertical video post |
| **Slim story** | A finished story as the desk sends it, without footage, edit and article text |
| **H3** | MiniMax H3: the AI model that generates the anchor's video in ComfyUI |
| **source_track** | Rendering mode where the anchor lip-syncs to our voice recording |
| **t8k** | The locked anchor render recipe |
| **LT** | Lower third: the headline bar under the anchor |
| **WARP** | Cloudflare's free VPN, used as YouTube's exit IP |
| **DNL** | Democracy News Live, the news site and YouTube channel RIG-Video makes videos for |
| **CMS** | DNL's editorial back office (also approves videos) |
| **Tailscale** | The private network between the machines (`100.x` addresses) |
