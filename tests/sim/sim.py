"""A night of the daily run, simulated on trijya-7 with the real pipeline code and stand-ins for everything else.

  python3 tests/sim/sim.py setup  <stories>          sandbox ~/rigsim (data, a copy of server/ studio-app/ vertical/, fakes)
  python3 tests/sim/sim.py run    <scenario> [hours] start fakes + API, play the scenario, watch, write the report

Real: app.py (monitor, queue, 07:00 stop, resume), worker.py (every step), store.py (locks, project.json), vo_pick.py
(the clip checker: shots, SigLIP-2 on the CPU, OCR), assemble916.py (the final 9:16 video), make_appearances.py,
build_st.py, assemble_story.py, lipsync_check.py, faster-whisper on the voices, ffmpeg.
Stand-ins (tests/sim/fakes.py, fakebin/, t3/, app/): YouTube (yt-dlp), the footage backend, the vision model, the script
writer, the voice box (ssh/scp + Chatterbox), the GPU render (run_multi.py), foley (no GPU), YouTube posting (refused).
Nothing touches production: own data folder, own ports (18770 API, 18787/18620/18780 fakes), no GPU
(CUDA_VISIBLE_DEVICES empty), the 07:00 stop's kill patterns point at the sandbox, posting keys blanked.

The clock: store.now() reads RIGVIDEO_CLOCK_FILE (seconds added), so the night starts at 23:58 IST whenever this runs.
Watching (every 10 s) -> $SIM/timeline.jsonl; problems -> $SIM/report.md:
  stale     a job marked running whose process is gone (for > 30 s)
  orphan    a process of a finished job still alive (> 30 s)
  budget    a job running longer than its budget
  stuck     a running job whose story has not changed for 20 min
  lock      a lock held for > 20 min by one process
  day       a night job still at work after 07:00
  end       a story neither done nor failed-with-a-reason when the run ends
"""
import datetime as dt, json, os, pathlib, re, shutil, signal, subprocess, sys, time

H = pathlib.Path.home()
SIM = pathlib.Path(os.environ.get("SIM", H / "rigsim"))
REPO = SIM / "repo"                                   # the branch's code, rsynced here before setup
DATA, APP = SIM / "data", SIM / "app"
TOOLS_PY = str(H / ".cache/anchor-tools/bin/python")
API_PY = str(H / "anchor-studio/rigvideo-api-venv/bin/uvicorn")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
BUDGET_MIN = {"write": 20, "voice": 30, "search": 60, "check": 45, "final": 40, "render": 60, "post": 10}

ARTICLES = [
    ("Earthquake of magnitude 6.8 strikes eastern Turkey", "TR",
     "An earthquake of magnitude 6.8 struck eastern Turkey early on Tuesday, collapsing buildings in the city of Malatya. "
     "Rescue teams pulled 40 people from the rubble of a six-storey block near the central market. The disaster agency "
     "AFAD said at least 112 people had died and more than 900 were injured across four provinces. Interior Minister Ali "
     "Yerlikaya said 3,400 rescuers had been sent to the region overnight. Aftershocks of up to magnitude 5.1 shook the "
     "area for hours, sending families into the streets in freezing weather. Hospitals in Malatya moved patients into "
     "tents in their car parks as engineers checked the buildings. President Recep Tayyip Erdogan said the state would "
     "rebuild every home that was lost. Schools in the four provinces will stay closed for a week."),
    ("Floods sweep through Kerala as dams open", "IN",
     "Heavy rain flooded large parts of Kerala on Monday after authorities opened the shutters of eleven dams. The state "
     "disaster authority said 27 people had died and 48,000 had moved to relief camps. Boats from the navy rescued "
     "families trapped on rooftops in Ernakulam and Thrissur. Chief Minister Pinarayi Vijayan said the rain was the "
     "heaviest in the region since 2018. Trains between Kochi and Thiruvananthapuram were suspended as tracks went under "
     "water. The weather office warned of more heavy rain for three days. Volunteers carried food and drinking water to "
     "villages cut off by landslides in Idukki."),
    ("Protesters clash with police in Tbilisi over election", "GE",
     "Thousands of protesters clashed with police outside the parliament in Tbilisi on Sunday night over the disputed "
     "election. Police used water cannon and tear gas as crowds threw bottles and set fires on Rustaveli Avenue. The "
     "interior ministry said 63 people were detained and 21 officers were injured. Opposition leaders said the vote "
     "had been rigged and called for a new election. President Salome Zourabichvili said she would not recognise the "
     "result. The European Union urged both sides to avoid violence. Protesters said they would return every night "
     "until the government stepped down."),
    ("Wildfire forces thousands to flee near Athens", "GR",
     "A fast-moving wildfire forced thousands of people to flee towns north of Athens on Wednesday. Strong winds pushed "
     "the flames through pine forests towards the suburbs of Varnavas and Marathon. The fire service said 410 "
     "firefighters, 9 planes and 12 helicopters were fighting the blaze. Civil protection minister Vassilis Kikilias "
     "said several homes had burned and two firefighters were treated for burns. Residents were told by text message "
     "to leave for the coast. Smoke covered the capital and the authorities warned people with breathing problems to "
     "stay indoors. Bulgaria and Italy sent firefighting planes to help."),
    ("Ferry capsizes off Indonesian island, dozens missing", "ID",
     "A ferry carrying 140 passengers capsized in rough seas off the Indonesian island of Sulawesi on Thursday. Rescuers "
     "pulled 92 people from the water and recovered 11 bodies, the search agency Basarnas said. Dozens of passengers are "
     "still missing as navy ships and fishing boats search the area. The ferry was sailing from Bau-Bau to Wakatobi "
     "when high waves hit it about two kilometres from the coast. Survivors said the boat tilted sharply before it "
     "sank. The transport ministry said it would investigate whether the ferry was overloaded. Families waited at the "
     "port in Bau-Bau for news of their relatives."),
    ("Strike on Kharkiv power plant cuts electricity", "UA",
     "A missile strike hit a power plant in Kharkiv early on Friday, cutting electricity to more than 200,000 homes. "
     "Regional governor Oleh Syniehubov said two workers were killed and five were injured. Firefighters spent four "
     "hours putting out the fire in the turbine hall. The energy ministry said engineers were bringing in mobile "
     "generators for hospitals and water pumps. Russia's defence ministry said it had struck energy facilities used "
     "by the Ukrainian army. Residents queued at shelters to charge their phones as temperatures fell below zero. "
     "President Volodymyr Zelensky called again for more air defence systems."),
]


def sh(*a, **k):
    return subprocess.run([str(x) for x in a], check=True, **k)


def night_date():
    return (dt.datetime.now(IST) + dt.timedelta(days=1)).date()


# ------------------------------------------------------------------ setup

def setup(n):
    if (SIM / "pids.json").exists():
        stop()
    for d in (DATA, APP, SIM / "t3", SIM / "media", SIM / "vo_cache"):
        shutil.rmtree(d, ignore_errors=True)
    for f in ("timeline.jsonl", "report.md", "fakes.log", "ytdlp.log", "api.log"):
        (SIM / f).unlink(missing_ok=True)
    APP.mkdir(parents=True)
    for d in ("server", "studio-app", "vertical"):
        shutil.copytree(REPO / d, APP / d, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "*.pt", "*.safetensors"))
    for d in ("voices", "videos", "qc_refs"):                     # the anchors' own media are not in git: copied from production
        src = H / "anchor-studio/studio-app/anchor_registry" / d
        if src.exists() and not (APP / "studio-app/anchor_registry" / d).exists():
            shutil.copytree(src, APP / "studio-app/anchor_registry" / d)
    for d in ("bg_options", "DNL Outro.mp4"):                     # the studio set and the outro: also production-only
        src = H / "anchor-studio/studio-app" / d
        if src.is_dir():
            shutil.copytree(src, APP / "studio-app" / d)
        elif src.exists():
            shutil.copy(src, APP / "studio-app" / d)
    nm = H / "anchor-studio/studio-app/lt_remotion/node_modules"     # the lower-third renderer's packages (not in git)
    if nm.exists():
        os.symlink(nm, APP / "studio-app/lt_remotion/node_modules")
    tools = APP / "studio-app" / "pipeline" / "tools"
    shutil.copy(REPO / "tests/sim/app/run_multi.py", tools / "sourcetrack" / "run_multi.py")
    shutil.copy(REPO / "tests/sim/app/start_backend.sh", tools / "footage" / "start_backend.sh")
    orch = APP / "studio-app" / "pipeline" / "orchestrator"
    with open(orch / "assets.py", "a") as f:                       # no picture searches on the internet
        f.write("\n\ndef story_pictures(*a, **k):\n    return []\n\n\ndef vo_pictures(*a, **k):\n    return []\n")
    (orch / "publish.py").write_text('NEEDS = ("SIM_NO_POSTING",)\n\ndef _token():\n    raise RuntimeError("sim: posting is off")\n')
    shutil.copytree(REPO / "tests/sim/t3", SIM / "t3")
    (SIM / "t3/repos/chatterbox/.venv/bin").mkdir(parents=True)
    py = SIM / "t3/repos/chatterbox/.venv/bin/python"             # a wrapper, not a symlink: a link loses the venv
    py.write_text(f'#!/bin/bash\nexec {TOOLS_PY} "$@"\n')
    py.chmod(0o755)
    (SIM / "t3/models/chatterbox").mkdir(parents=True)
    (SIM / "media").mkdir()
    ff = str(H / "anchor-studio/repos/ffmpeg-shared/current/bin/ffmpeg")
    pats = ["testsrc2", "smptebars", "mandelbrot", "rgbtestsrc", "testsrc", "cellauto"]
    for i in range(6):                                              # 36 s, a new picture every 4-6 s (shots for the checker)
        parts, ins, k, t = [], [], 0, 0
        while t < 36:
            d = 4 + (i + k) % 3
            ins += ["-f", "lavfi", "-t", str(d), "-i", f"{pats[(i + k) % 6]}=s=854x480:r=25"]
            parts.append(f"[{k}:v]hue=h={(i * 60 + k * 37) % 360}[v{k}]")
            k, t = k + 1, t + d
        fc = ";".join(parts) + ";" + "".join(f"[v{j}]" for j in range(k)) + f"concat=n={k}:v=1:a=0[v]"
        sh(ff, "-v", "error", "-y", *ins, "-f", "lavfi", "-t", "36", "-i", "sine=f=220:sample_rate=44100", "-filter_complex", fc,
           "-map", "[v]", "-map", f"{k}:a", "-t", "36", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
           SIM / "media" / f"base{i}.mp4")
    (SIM / "faults.json").write_text("{}")
    (SIM / "clock").write_text("0")
    DATA.mkdir()
    env = dict(os.environ, STUDIO_DATA=str(DATA))
    sh(TOOLS_PY, APP / "server/store.py", "adduser", "sim@example.com", "Sim", "admin", "dnl", input=b"sim-pass\n", env=env, cwd=APP / "server")
    sel = {"picks": [{"event_id": f"sim{i:05d}event", "headline": h, "body": body, "label": {"country": c, "category": "disaster"},
                      "sources": 5, "age_h": 3} for i, (h, c, body) in enumerate((ARTICLES * 3)[:n])]}
    (DATA / "selection").mkdir()
    (DATA / "selection" / f"{night_date()}.json").write_text(json.dumps(sel, indent=1))
    for f in ("calibration.json",):
        src = H / "anchor-studio/rigvideo-data" / f
        if src.exists():
            shutil.copy(src, DATA / f)
    print(f"setup: {n} stories for the night of {night_date()}; sandbox {SIM}")


# ------------------------------------------------------------------ run

def env():
    e = dict(os.environ)
    e.update(SIM=str(SIM), SIM_PY=TOOLS_PY, STUDIO_DATA=str(DATA), RIGVIDEO_APP=str(APP / "studio-app"),
             RIGVIDEO_CLOCK_FILE=str(SIM / "clock"), RIGVIDEO_NO_SELECTION="1", RIGVIDEO_NIGHT_GPU="0", RIGVIDEO_DAILY_AUTO="1",
             RIGVIDEO_FOOTAGE_API="http://127.0.0.1:18787/api", RIGVIDEO_FOOTAGE_PORT="18787",
             RIGVIDEO_COMFY_MATCH="[m]ain.py --listen 0.0.0.0 --port 18199",
             VO_YTDLP=str(REPO / "tests/sim/fakebin/ytdlp"), VO_VLM="http://127.0.0.1:18620/v1", VO_CACHE=str(SIM / "vo_cache"),
             VO_ASSETS=str(APP / "studio-app"), VO_ASSEMBLE=str(APP / "vertical/assemble916.py"),
             LLM_PROVIDERS=json.dumps([{"name": "sim-t3", "base_url": "http://127.0.0.1:18780/v1", "model": "sim", "key_env": "SIM_KEY"}]),
             SIM_KEY="sim", ANCHOR_VOICE_HOST="sim@t3", ANCHOR_VOICE_ROOT=str(SIM / "t3"), ANCHOR_VOICE_KEY="/dev/null",
             CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1", RIGVIDEO_STALL_MIN=os.environ.get("RIGVIDEO_STALL_MIN", "4"), RIGVIDEO_DL_TIMEOUT="120", TRANSFORMERS_OFFLINE="1",
             YT_CLIENT_ID="", YT_CLIENT_SECRET="", YT_REFRESH_TOKEN="", YT_PENDING_PLAYLIST_ID="", YT_BULLETIN_PLAYLIST_ID="",
             PATH=f"{REPO / 'tests/sim/fakebin'}:{os.environ['PATH']}")
    return e


def start_api():
    log = open(SIM / "api.log", "a")
    return subprocess.Popen(["nice", "-n", "19", API_PY, "app:app", "--host", "127.0.0.1", "--port", "18770"], cwd=APP / "server", env=env(),
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


def set_clock(at):
    """Make store.now() read `at` (IST) from this moment on."""
    (SIM / "clock").write_text(str((at - dt.datetime.now(IST)).total_seconds()))


def sim_now():
    return dt.datetime.now(IST) + dt.timedelta(seconds=float((SIM / "clock").read_text()))


def fault(part, **kw):
    f = json.loads((SIM / "faults.json").read_text())
    f.setdefault(part, {}).update(kw)
    (SIM / "faults.json").write_text(json.dumps(f))


def stop():
    try:
        pids = json.loads((SIM / "pids.json").read_text())
    except (OSError, ValueError):
        pids = {}
    for pid in pids.values():
        try:
            os.killpg(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    me, mine = os.getpid(), set()
    while me > 1:                                                  # never this process or the shell that started it
        mine.add(me)
        me = int(pathlib.Path(f"/proc/{me}/stat").read_text().rsplit(")", 1)[1].split()[1])
    for pr in procs():                                             # every process the sandbox started carries SIM=
        if pr["pid"] in mine or not sandboxed(pr["pid"]):
            continue
        try:
            os.kill(pr["pid"], signal.SIGKILL)
        except ProcessLookupError:
            pass
    (SIM / "pids.json").unlink(missing_ok=True)


def sandboxed(pid):
    try:
        return f"SIM={SIM}".encode() in pathlib.Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
    except OSError:
        return False


def procs():
    out = subprocess.run(["ps", "-eo", "pid=,pgid=,etimes=,args="], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        p = line.split(None, 3)
        if len(p) == 4:
            rows.append({"pid": int(p[0]), "pgid": int(p[1]), "age": int(p[2]), "args": p[3]})
    return rows


def lock_holders():
    """{lock file name: [(pid, READ|WRITE)]} from /proc/locks (flock)."""
    ino = {}
    for f in DATA.glob("*.lock"):
        ino[f.stat().st_ino] = f.name
    out = {}
    for line in pathlib.Path("/proc/locks").read_text().splitlines():
        p = line.split()
        if len(p) >= 6 and p[1] == "FLOCK" and p[0].endswith(":") and "->" not in line:
            i = int(p[5].split(":")[-1])
            if i in ino:
                out.setdefault(ino[i], []).append((int(p[4]), p[3]))
    return out


def projects():
    out = []
    for d in (DATA / "projects").glob("*"):
        try:
            out.append(json.loads((d / "project.json").read_text()))
        except (OSError, ValueError):
            pass
    return out


SCENARIOS = {
    # minutes after 00:00 (sim clock) -> action. "clean": nothing goes wrong; the pipeline must make every video.
    "clean": [],
    # what went wrong on real nights, and what can: each must cost at most the story it hits, never the night.
    "faults": [
        (0, "fault('ytdlp', hang_every=13)"),                       # some downloads never end (2026-12-03: 4 h hang)
        (0, "fault('footage', stall=['Kharkiv'], long_every=5)"),   # one story's search never moves; 12-hour streams found
        (10, "fault('vision', down=True)"), (16, "fault('vision', down=False)"),
        (25, "fault('t3', down=True)"), (40, "fault('t3', down=False)"),
        (50, "restart_api()"),                                      # the API restarts mid-night (deploy, crash)
        (60, "kill_one('check')"),                                  # a worker is killed (OOM, someone's pkill)
        (70, "fault('writer', first_token_s=60)"), (80, "fault('writer', first_token_s=0)"),
    ],
    # the same faults, compressed into ~40 minutes
    "faults_short": [
        (0, "fault('ytdlp', hang_every=13)"), (0, "fault('footage', stall=['Kharkiv'], long_every=5, live_every=6)"),
        (5, "fault('vision', down=True)"), (9, "fault('vision', down=False)"),
        (12, "fault('t3', down=True)"), (18, "fault('t3', down=False)"),
        (22, "restart_api()"), (26, "kill_one('check')"),
        (30, "fault('writer', first_token_s=60)"), (34, "fault('writer', first_token_s=0)"),
    ],
    # 07:00: whatever is at work stops and goes back in line; nothing of ours is left on the machine
    "dawn": [(0, "fault('render', secs=600)"), (35, "jump('06:58')")],
    # slow but alive: every outside step takes longer than the watchdog's quiet limit (RIGVIDEO_STALL_MIN, 4 min in
    # the sim) yet keeps working; nothing may be stopped, every video must come out
    "slow_alive": [(0, "fault('render', secs=400)"), (0, "fault('vision', delay_s=330, slow_every=6)"),
                   (0, "fault('writer', first_token_s=40, tps=8)"), (0, "fault('footage', delay_s=300)"),
                   (0, "fault('ytdlp', slow_s=330, slow_every=6)")],
}


def run(name, hours):
    stop()
    set_clock(dt.datetime.combine(night_date() - dt.timedelta(days=1), dt.time(23, 58, 30), IST))
    fk = subprocess.Popen([TOOLS_PY, str(REPO / "tests/sim/fakes.py")], env=env(), cwd=SIM, start_new_session=True,
                          stdout=open(SIM / "fakes.out", "a"), stderr=subprocess.STDOUT)
    state = {"api": start_api()}
    (SIM / "pids.json").write_text(json.dumps({"fakes": fk.pid, "api": state["api"].pid}))
    t_end = time.time() + hours * 3600
    plan = sorted(SCENARIOS[name])
    seen, problems, holders, first_change = {}, [], {}, {}
    t00 = None

    def restart_api():
        os.killpg(state["api"].pid, signal.SIGKILL)
        state["api"].wait()
        time.sleep(5)
        state["api"] = start_api()
        (SIM / "pids.json").write_text(json.dumps({"fakes": fk.pid, "api": state["api"].pid}))

    def kill_one(job):
        for p in projects():
            j = (p.get("_jobs") or {}).get(job)
            if j and j.get("state") == "running" and j.get("os_pid") and j.get("night"):
                os.killpg(j["os_pid"], signal.SIGKILL)
                return note(f"killed {p['id']} {job}")
        plan.append(((time.time() - t00) / 60 + 2, f"kill_one('{job}')"))   # nothing at work yet: try again in 2 min

    def jump(hhmm):
        set_clock(dt.datetime.combine(night_date(), dt.time.fromisoformat(hhmm), IST))

    def note(msg):
        line = {"t": sim_now().strftime("%H:%M:%S"), "event": msg}
        with open(SIM / "timeline.jsonl", "a") as f:
            f.write(json.dumps(line) + "\n")
        print(line, flush=True)

    def problem(kind, key, msg):
        if (kind, key) not in seen:
            seen[(kind, key)] = sim_now().strftime("%H:%M:%S")
            problems.append({"t": seen[(kind, key)], "kind": kind, "key": key, "msg": msg})
            note(f"PROBLEM {kind}: {msg}")

    while time.time() < t_end:
        now = sim_now()
        if t00 is None and now.time() < dt.time(12) and now.date() == night_date():
            t00 = time.time()
            note("00:00 night window opens")
        while t00 is not None and plan and (time.time() - t00) / 60 >= plan[0][0]:
            at, act = plan.pop(0)
            note(f"scenario: {act}")
            eval(act)
        ps, rows = projects(), procs()
        alive = {r["pid"] for r in rows}
        groups = {}
        for r in rows:
            groups.setdefault(r["pgid"], []).append(r)
        snap = {"t": now.strftime("%H:%M:%S"), "stories": []}
        for p in ps:
            if p.get("_workspace") != "dnl":
                continue
            jobs = p.get("_jobs") or {}
            snap["stories"].append({"id": p["id"][:24], "stage": p.get("stage"), "format": p.get("format"),
                                    "edit": (p.get("edit") or {}).get("state"), "render": (p.get("render") or {}).get("state"),
                                    "final": (p.get("final") or {}).get("state"),
                                    "jobs": {k: [j.get("state"), (j.get("note") or "")[:50]] for k, j in jobs.items()}})
            for k, j in jobs.items():
                key = f"{p['id']}/{k}/{j.get('os_pid')}"
                if j.get("state") == "running":
                    first_change.setdefault(key, (time.time(), p.get("updatedAt")))
                    if j.get("os_pid") and j["os_pid"] not in alive:
                        if time.time() - first_change.setdefault(key + "/dead", (time.time(), 0))[0] > 30:
                            problem("stale", key, f"{p['id']} {k}: marked running, process {j['os_pid']} gone")
                    if j.get("night"):
                        started = dt.datetime.fromisoformat(j["night"])
                        mins = (now - started).total_seconds() / 60
                        if mins > BUDGET_MIN.get(k, 60):
                            problem("budget", key, f"{p['id']} {k}: at work {mins:.0f} min (budget {BUDGET_MIN.get(k)})")
                    t0, upd = first_change[key]
                    if upd != p.get("updatedAt"):
                        first_change[key] = (time.time(), p.get("updatedAt"))
                    elif time.time() - t0 > 20 * 60 and j.get("night"):
                        problem("stuck", key, f"{p['id']} {k}: no change for 20 min ({(j.get('note') or '')[:60]})")
            for k, j in list(jobs.items()):
                pass
        # orphans: a process group whose leader (a job's worker) is gone but members live on
        job_pgids = {j.get("os_pid") for p in ps for j in (p.get("_jobs") or {}).values() if j.get("state") == "running"}
        for pg, members in groups.items():
            if pg in alive or pg in job_pgids or not any(sandboxed(m["pid"]) for m in members):
                continue
            if pg in (state["api"].pid, fk.pid):
                continue
            old = [m for m in members if m["age"] > 30]
            if old:
                problem("orphan", str(pg), f"process group {pg} has no leader; left: " + "; ".join(m["args"][:90] for m in old[:3]))
        for lk, hs in lock_holders().items():
            for pid, mode in hs:
                k = f"{lk}/{pid}"
                holders.setdefault(k, time.time())
                if time.time() - holders[k] > 20 * 60:
                    who = next((r["args"][:100] for r in rows if r["pid"] == pid), "?")
                    problem("lock", k, f"{lk} held {mode} by {pid} for 20+ min: {who}")
        if not store_in_window(now) and t00 is not None:
            for p in ps:
                for k, j in (p.get("_jobs") or {}).items():
                    if j.get("state") == "running" and j.get("night") and j.get("os_pid") in alive and now.time() > dt.time(7, 2):
                        problem("day", f"{p['id']}/{k}", f"{p['id']} {k} still at work at {now:%H:%M}")
        with open(SIM / "timeline.jsonl", "a") as f:
            f.write(json.dumps(snap) + "\n")
        terminal = lambda p: p.get("stage") == "done" or any(j.get("state") == "failed" for j in (p.get("_jobs") or {}).values()) \
            and not any(j.get("state") == "running" for j in (p.get("_jobs") or {}).values())
        dnl = [p for p in ps if p.get("_workspace") == "dnl"]
        if t00 and dnl and all(terminal(p) for p in dnl) and not plan:
            note("every story is done or failed")
            break
        if t00 and name == "dawn" and now.time() > dt.time(7, 5):
            break
        time.sleep(10)
    report(name, problems)
    stop()


def store_in_window(t):
    return dt.time(0) <= t.time() < dt.time(7)


def report(name, problems):
    ps = [p for p in projects() if p.get("_workspace") == "dnl"]
    lines = [f"# Night simulation: {name} ({sim_now():%Y-%m-%d %H:%M} sim clock)", "", "## Stories", "",
             "| story | format | stage | edit | render | final | failed jobs |", "|---|---|---|---|---|---|---|"]
    for p in sorted(ps, key=lambda p: p["id"]):
        bad = "; ".join(f"{k}: {(j.get('error') or '')[:80]}" for k, j in (p.get("_jobs") or {}).items() if j.get("state") == "failed")
        lines.append(f"| {p['id'][:30]} | {p.get('format')} | {p.get('stage')} | {(p.get('edit') or {}).get('state')} | "
                     f"{(p.get('render') or {}).get('state')} | {(p.get('final') or {}).get('state')} | {bad} |")
        back_in_line = name == "dawn" and ((p.get("render") or {}).get("state") == "queued" or all(
            (j.get("note") or "").startswith("Waiting for the night") for j in (p.get("_jobs") or {}).values()))
        if p.get("stage") != "done" and not bad and not back_in_line:      # dawn: 07:00 puts unfinished work back in line
            problems.append({"t": sim_now().strftime("%H:%M:%S"), "kind": "end", "key": p["id"],
                             "msg": f"{p['id']}: not done and no failure ({p.get('stage')}, jobs {list((p.get('_jobs') or {}))})"})
    lines += ["", "## Problems", ""] + ([f"- {x['t']} **{x['kind']}** {x['msg']}" for x in problems] or ["- none"])
    (SIM / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if sys.argv[1] == "setup":
        setup(int(sys.argv[2]))
    elif sys.argv[1] == "run":
        run(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 7)
    elif sys.argv[1] == "stop":
        stop()
