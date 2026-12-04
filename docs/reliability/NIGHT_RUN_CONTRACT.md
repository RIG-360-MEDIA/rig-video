# The night run: how it must behave, what can go wrong, and how we test it

Written 2026-12-03 after the night of 12-02→03, when one clip check finished its work at 02:53 but its job never
ended, and held the machine until the 07:00 stop. Every story behind it waited all night.

## 1. How the pipeline must behave in production

The daily run has no person watching it between 00:00 and 07:00. So the pipeline itself must guarantee these rules.
Each rule is checked by the simulation (section 4); a change that breaks one does not ship.

| # | Rule | What it means in practice |
|---|---|---|
| R1 | **Every step is bounded.** | Each step (write, voice, search, check, final, render, post) has a hard time limit. When it runs out, the step's whole process tree is killed and the step counts as failed. No step can run on past its limit, whatever its children do. |
| R2 | **A finished step leaves nothing behind.** | When a step ends (done, failed, timed out, stopped at 07:00), every process it started is gone. No leftover process holds a pipe, a lock, the GPU or a file being written. |
| R3 | **Done means the output exists, not that a pipe closed.** | A step's success is judged by its result file being complete and valid. A helper that exits after writing its result has finished, even if something it started is still hanging. |
| R4 | **One story's trouble never stops another story.** | Locks are held only for bounded work. A failure, hang or bad input in one story costs at most that story's step, never the night. |
| R5 | **Waiting work gets its turn.** | A render waiting for the machine gets it within a bounded time: new searches and checks do not start while a render waits. Checks run one at a time but each is bounded, so the queue drains. |
| R6 | **Passing errors are retried, real errors fail fast.** | A dropped connection, a 503, a vision-model miss or a t3 blip is retried a bounded number of times with backoff. A permanent error (no footage at all, a broken script) fails the step at once with a plain reason. |
| R7 | **Every state can be recovered.** | After a crash, a restart, a kill or 07:00, every job is either running with a live process of its own, waiting with a reason, or failed with a reason. Never "running" without a process. Never two copies of one job. A story never sits in a stage with no job to move it on. |
| R8 | **The night window is exact.** | Nothing new starts outside 00:00–07:00. At 07:00 everything at work stops, our GPU tenants come back, and the work goes back in line for the next night. Nothing starts that cannot finish before 07:00 (an anchor render after ~06:00). |
| R9 | **Inputs are bounded before expensive work.** | No video longer than 40 minutes, no live stream, no video of unknown length is downloaded whole, transcribed or split. Downloads have a size and time limit. |
| R10 | **The daily run moves by itself.** | Selection → write → voice → search → check → type decision → render → final → upload, with no person needed until Post. A failed step of a daily story is tried once more by itself before it waits for an editor. |
| R11 | **Every stop says why.** | Each timeout, retry and failure is logged with its cause (which video, which server, how long), so the morning report names the root cause. |
| R12 | **With the GPU to ourselves, every story with usable footage becomes a video.** | Shared-GPU slowness or someone else killing our processes are the only accepted reasons for a missing video. |

## 2. What can go wrong (edge cases)

Found by reading all of the pipeline code (2026-12-03) and by two independent code audits. File:line refers to
`main` at 2d670c5 (v1.1.4). Severity: **night** = can stop the whole night; **story** = loses one story;
**quality** = a worse video, silently; **minor**.

### 2.1 Processes and pipes (the 12-03 failure and its relatives)

| # | Where | What happens | Sev |
|---|---|---|---|
| P1 | `worker.run()` worker.py:77 | Reads the child's output until end-of-file with no time limit. Any leftover grandchild holding the pipe hangs the job for ever (12-03: 4 h). Every `run()` caller is exposed: vo_pick, assemble916, clean_shots, build_st, assemble_story, ssh/scp. | night |
| P2 | `ytdlp_node.sh` (social_verifier) | A bash wrapper that runs yt-dlp as its child. Every `subprocess.run(..., timeout=)` on it kills only bash; yt-dlp (and its ffmpeg) live on. Callers: vo_pick.download, worker.download_source, assemble916.download, the footage backend's transcript and clip downloads. | night |
| P3 | vo_pick.py:58 | Its download has no `--socket-timeout` and does not capture output: the leftover yt-dlp holds vo_pick's stdout = the worker's pipe → P1. **This was 12-03.** | night |
| P4 | sound916.py:95-100 | Foley (`infer.py`) has no time limit and writes to the worker's pipe. On a shared GPU it crawled 4.5 h (Pakistan, 12-01). A foley failure fails the whole final video although foley is optional. | night |
| P5 | assemble916.py:101, cropcheck.py | The crop check has no subprocess limit; 300 s × 2 servers per model call; on failure every cut silently goes whole-frame. | night / quality |
| P6 | app.py:185 | At 07:00 the footage backend gets only SIGTERM, not its process group; a transcription in progress and its yt-dlp children run on into the day. | night (day GPU) |
| P7 | gpu.py:35,46 | `nvidia-smi` has no time limit; called while a render holds the exclusive lock. | minor |

### 2.2 Inputs that are too big

| # | Where | What happens | Sev |
|---|---|---|---|
| I1 | vo_pick.py:467, worker.py:547,1190 | A video whose length is unknown (backend info fetch failed, or a live stream) becomes length 0 and passes the 40-min check. A live stream is then "downloaded" for ever. The live-title filter exists only on the anchor path. | night |
| I2 | transcript.py:108-163 | Speech-to-text has no length cap on the anchor path (`maxdur` only on VO) and none when the length is unknown: a 12-hour video holds the one transcription slot (12-01). | night |
| I3 | assets.py:162 | A picture fetch reads with no size cap; a trickling server can hang it. | minor |

### 2.3 Waiting and locks

| # | Where | What happens | Sev |
|---|---|---|---|
| L1 | worker.py:1551 | A render waits for the exclusive search lock with no limit; flock gives a waiting writer no priority, so a steady stream of searches and checks keeps it out (12-03: FSB waited 00:02→07:00). While it waits no other render starts. | night |
| L2 | app.py:121,221 | The queue puts a "rendering" story first. If its render job is gone (API restart between marking and starting, spawn error), no render ever starts again. | night |
| L3 | worker.py:577 `poll` | Gives up only after 1 h with no change; no overall cap. Anything that keeps changing a progress string is waited for indefinitely. Shared-GPU speech-to-text made 10 searches time out on 12-03. | night |
| L4 | groq_pool.py:49 (backend) | The backend's local LLM client: 600 s timeout × 3 tries per call. A stuck model costs ~30 min per video while progress text still moves. | night |
| L5 | search.py:52,72 (backend) | When the YouTube API quota is spent, a blocking 60 s yt-dlp search runs inside the async server and freezes it; the worker's 3 s health check thinks it is down and `start_backend.sh` kills the live backend, failing every story's running keywords. | story ×N |
| L6 | worker.py:207 + writer.py:86 | Writes hold the shared t3 lock while queueing for the writer lock; ~10 queued daily writes keep voices waiting. | minor (delay) |
| L7 | worker.py:47,99; store.py:92 | ssh/scp to t3 have no keepalive (scp no connect timeout): a dropped link hangs voice or render prep inside the t3 and voice locks. | night |

### 2.4 State and recovery

| # | Where | What happens | Sev |
|---|---|---|---|
| S1 | app.py:191 monitor | Acts only on jobs whose process died. A live but stuck job is never touched before 07:00; at 07:00 it is restarted uncounted, so it can lock up again the next night. | night |
| S2 | worker.py:1277,1330,1372 | A check that gave up waiting for voices (30 min) edits on estimated timing; when voices arrive and no beat moved > 0.5 s, nothing queues the render. The story silently stops. | story |
| S3 | worker.py:1828 | Any exception fails a job for good; daily stories have nobody to press Retry at night. One vision-model miss, one backend 5xx, one ssh blip ends the story. | story |
| S4 | worker.py:1053 start_job | Writes "running" before starting, keeping the old dead pid: the monitor can start a second copy. | story |
| S5 | app.py:135 resume (render) | A render that dies outside 07:00 is requeued but its ComfyUI keeps the GPU and paused tenants return only by the 5 h timer. | story |
| S6 | app.py:115 alive() | Only checks that /proc/pid exists; after a reboot a reused pid can look "running" for ever, and 07:00 would kill an unrelated process group. | minor, high harm |
| S7 | worker.py:722,1110 | After a backend restart a footage project left in "analyzing" is error for good; the saved project id is reused for ever, so that beat can never be searched again. | story |
| S8 | assemble916.py:122, vconv.py:672 | A half-written converter output (07:00 kill) is reused because it exists; vconv does not check the encoder's exit code. | story |
| S9 | vo_pick.py:93 | The shots cache is written in place; a kill mid-write drops that video from every later run. | quality |
| S10 | transcript.py:72 | A failed speech-to-text is cached as "no transcript" for good. | quality |
| S11 | worker.py:216,933,1357 | Next steps start after the state change; a kill between leaves a stage with no job. | story (rare) |
| S12 | app.py:225 | An API restart while selection runs starts a second selection. | minor |

### 2.5 Window edges and quality gates

| # | Where | What happens | Sev |
|---|---|---|---|
| W1 | app.py:221 | An anchor render can start at 06:59 and is thrown away at 07:00. | minor |
| W2 | worker.py:1810 | The `cut` job skips the night gate and starts the footage backend (GPU) by day. | minor |
| Q1 | assemble916.py:113, sound916.py:115 | A beat with no cuts loses its narration; a short beat's voice runs over the next. | quality |
| Q2 | vo_pick.py:541,754 | A frame that cannot be read raises outside any try: the whole story fails after all its work. | story (rare) |
| Q3 | worker.py:1580 | A lip-sync check that times out counts as a pass. | quality |

## 3. The fix, as built (branch `night-reliability`)

No wall-clock limit decides alone (user 2026-12-04): a slow job that keeps working runs as long as it needs. The only
time rule is the 07:00 window.

1. **Leftovers can no longer hold anything (P1–P5, P7).** Every yt-dlp call — worker (`run_group`), `vo_pick.py`,
   `assemble916.py`, and the footage backend (`app/core/proc.run_group`: search, info, captions audio, clips, verifier)
   — runs in its own process group; on a timeout the whole group is killed, and on exit nothing of it is left. `worker.run`
   clears the step's group when the command ends, so "finished" means finished. Network calls have stall timeouts
   (`--socket-timeout 30`, ssh keep-alives, scp connect timeout); none of these is a limit on total work.
2. **Watchdog in the API monitor (S1, L1–L3, S3, S11).** Every minute, for each night job: is anything moving? Its
   processes' CPU, their disk writes (a download), its log, its progress in project.json, the service it waits on
   (ComfyUI, the footage backend, the vision model). Waiting its turn (note "Waiting…", or blocked on a lock) is not
   judged. `RIGVIDEO_STALL_MIN` (25) minutes with nothing moving = stuck: everything it started is killed and it is
   started again once; stuck twice = failed with the reason. A failed night step is retried once by itself 10 min later.
3. **Locks.** A render waiting for the GPU holds back new searches/checks (`render_turn` / `search_turn`), so a stream
   of shared search locks can no longer starve it. A story marked rendering with no render at work goes back in line.
4. **Inputs at the source (I1–I3).** Downloads skip live streams and videos longer than the step keeps (`--match-filter`).
5. **Passing errors.** Vision calls: 3 rounds with backoff, a heartbeat line while a call is out. Foley failing = the
   video goes out with voice only (logged), not lost. A failed or lost footage project is replaced, not reused.
   Caches and converted shots are written atomically (a kill mid-write cannot leave a half file that looks done).
6. **Setup.** `ops/doctor.py` checks the render assets that are not in git (anchor voices/videos/QC refs, studio set,
   outro, lower-third packages): the simulator found a checkout without them fails every render.

## 4. The simulation

`tests/sim/` runs a whole night on trijya-7 in a sealed sandbox (`~/rigsim`): the **real** API, monitor, worker
steps, locks, clip checker (on the CPU), final-video assembly and render assembly, with stand-ins for YouTube, the
footage backend, the vision model, the script writer, the voice box and the GPU render. Its clock starts at 23:58 IST
whenever it is run. Faults are switched on and off during the night. Every 10 s it checks the rules above:
stale jobs (R7), leftover processes (R2), budgets (R1), stuck jobs (R1/R4), long-held locks (R4/R5), work after
07:00 (R8), and at the end that every story is done or failed with a reason (R7/R12).

Scenarios:
- **clean**: 6 stories, nothing goes wrong. Every video must be made.
- **faults**: what went wrong on real nights and what can: hanging downloads (12-03), a live stream of unknown
  length, a 12-hour video, one story's search that never moves, the vision model down 6 min, t3 offline 15 min, an API
  restart mid-night, a worker killed, a slow writer. Each must cost at most the story it hits.
- **dawn**: a render at work at 07:00; it must stop, go back in line, and leave nothing running.
- **slow_alive**: every outside step far slower than the watchdog's quiet limit (4 min in the sim) but still working —
  a 15-min render per appearance, 7-min vision answers, a writer 5 min to its first word, 10-min searches, 5-min
  downloads. Nothing may be stopped; every video must come out.

Results: section 5 (filled in from `~/rigsim/report.md` after each run).

## 5. Results

Run on trijya-7, 2026-12-03 21:00–23:38 IST, code = v1.1.4 (`main` 2d670c5) plus test hooks only. No GPU, `nice 19`;
the sandbox left no process behind (checked).

### Clean night (6 stories, nothing goes wrong): PASS
All 6 made by themselves in 31 simulated minutes: written, voiced, searched, clip-checked, switched to anchor + footage
(the fake footage left beats short), voiced again, rendered, assembled. No rule broken. (Posting is off in the sandbox.)
So the happy path works; the nights are lost to the unhappy paths below.

### Faults night (same 6 stories, faults switched on): FAIL, 0 of 6 videos
| sim time | what happened | rule broken | edge case |
|---|---|---|---|
| 00:00 | the Kharkiv story's footage search never moves (fault) | | |
| 00:03 | the protest story's clip check starts; some of its downloads hang (fault) | | |
| 00:18 | 15 min download limit: vo_pick kills the wrappers; **17 leftover downloaders keep running**, holding the check's output | R2 | P1, P2, P3 |
| 00:20 | the stalled search has held the search lock 20+ min, still "searching" (gives up only after 1 h) | R1, R4 | L3 |
| 00:22 | the protest check has held the check lock and search lock 20+ min; it will never end (the 12-03 failure, reproduced) | R1, R3, R4 | P1 |
| 00:24–00:30 | the other 4 checks: "waiting its turn", no change for 20 min | R4, R5 | P1 |
| 00:26 | a check worker killed (fault): the API restarts it, it waits behind the stuck one | (handled) | |
| 00:43 | run ends: **every story still "running", none done, none failed with a reason** | R7, R12 | S1 |

The vision model down 4 min, t3 down 6 min, the API restart and the slow writer did not show up as failures of their
own in this run: everything was already stuck behind the hung check, so those faults were not really tested. They get
their own scenarios after the fix.

Not yet run: **dawn** (07:00 with a render at work). Needs a free evening slot; the real night runs 00:00–07:00.

### After the fix (branch `night-reliability`, 2026-12-04, trijya-7, CPU only, `nice 19`)

Sim quiet limit `RIGVIDEO_STALL_MIN=4`, download cap `RIGVIDEO_DL_TIMEOUT=120` (production: 25 min and 900 s; the cap
stays below the limit in both).

**Faults night (6 stories, every fault above): PASS — 5 of 6 videos, no rule broken.** Hanging downloads were given
up by their own cap; the live stream was skipped by yt-dlp's filter; the 4-min vision outage was waited out; t3's
6-min outage, the API restart and the killed worker were recovered by themselves. The 6th story (its search made to
never move) was stopped, started again once, then failed with "No progress … Stopped twice; it needs a look" — it cost
that story only. Posting shows failed only because the sandbox has no YouTube keys.

Found and fixed on the way (runs 1–2): a lock holder still showing a stale "Waiting its turn" note (the watchdog now
reads lock waits from the kernel, never notes); the sim's quiet limit below the per-download cap; a 4-min vision
outage failing a story (now waited out up to 15 min).
