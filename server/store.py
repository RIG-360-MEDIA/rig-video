"""Studio data on disk (trijya-7), shared by the web server and the job workers. Stdlib only.

  <DATA>/projects/<id>/project.json   a Project (web/src/data/types.ts) plus private keys starting with "_"
  <DATA>/projects/<id>/...            its media (voice takes, clips, uploads, render), served as /files/<id>/...
  <DATA>/users.json                   accounts (scrypt hashes); made with `python store.py adduser ...`
  <DATA>/prefs/<user>.json            defaults and hidden picks
  <DATA>/selection/<date>.json        today's DNL picks
Every read-modify-write of a project holds an flock on its folder, so the server and the workers never overwrite
each other."""
import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import sys

HOME = pathlib.Path.home()
DATA = pathlib.Path(os.environ.get("STUDIO_DATA", HOME / "anchor-studio" / "rigvideo-data"))
PROJECTS = DATA / "projects"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
WORKSPACES = {"dnl": {"id": "dnl", "name": "DNL", "kind": "dnl", "picksFeed": True}}


def now():
    t = dt.datetime.now(IST)
    if os.environ.get("RIGVIDEO_CLOCK_FILE"):                       # the simulation's clock (tests/sim): seconds to add
        try:
            t += dt.timedelta(seconds=float(pathlib.Path(os.environ["RIGVIDEO_CLOCK_FILE"]).read_text()))
        except (OSError, ValueError):
            pass
    return t


def stamp():
    return now().isoformat(timespec="seconds")


def pdir(pid):
    if not re.fullmatch(r"[a-z0-9-]{3,60}", pid or ""):
        raise KeyError(pid)
    return PROJECTS / pid


@contextlib.contextmanager
def _lock(path, shared=False):
    """shared: many holders at once (footage searches, clip checks), all kept out while one exclusive holder (a render) runs."""
    with open(path, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _write(f, data):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    os.replace(tmp, f)


def read(pid):
    d = pdir(pid)
    if not (d / "project.json").exists():
        raise KeyError(pid)
    with _lock(d / ".lock"):
        return json.loads((d / "project.json").read_text())


def update(pid, f):
    """f(project) mutates it in place under the lock; returns the saved project."""
    d = pdir(pid)
    with _lock(d / ".lock"):
        p = json.loads((d / "project.json").read_text())
        f(p)
        p["updatedAt"] = stamp()
        _write(d / "project.json", p)
        return p


def job(pid, kind, **fields):
    """Merge fields into the project's running job of this kind (write, voice, search, render); None removes it."""
    def f(p):
        jobs = p.setdefault("_jobs", {})
        if fields.get("state") is None and "state" in fields:
            jobs.pop(kind, None)
        else:
            jobs[kind] = {**jobs.get(kind, {}), **fields}
    return update(pid, f)


@contextlib.contextmanager
def search_turn():
    """The shared machine lock for footage searches, clip checks, final videos, keyword searches and cuts (many at
    once). A render waiting for the machine goes first: it holds the gate, so new holders wait at the gate until the
    render has had its turn. flock has no queue: without the gate a steady stream of searches and checks kept the FSB
    render out from 00:02 to 07:00 (2026-12-03). Every wait here is a lock wait the kernel shows (wchan), which is how
    the API's watchdog tells waiting from stuck."""
    with _lock(DATA / "gate.lock", shared=True):                   # held only to get in, never while working
        held = _lock(DATA / "search.lock", shared=True)
        held.__enter__()
    try:
        yield
    finally:
        held.__exit__(None, None, None)


@contextlib.contextmanager
def render_turn():
    """The machine for a render, alone: takes the gate (new work waits), then waits for the work already in."""
    with _lock(DATA / "gate.lock"), _lock(DATA / "search.lock"):
        yield


# ---------------------------------------------------------------- the shared boxes' GPUs (t3, t8): ours per job

T8 = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-i", os.environ.get("RIGVIDEO_T8_KEY", str(HOME / ".ssh" / "rigvideo_deploy_t8")),
      os.environ.get("RIGVIDEO_T8_HOST", "trijya-8@100.95.0.11")]
HOLD_REFRESH_S = 20 * 60                                            # the box gives a turn back after 90 min unrefreshed


@contextlib.contextmanager
def hold(box):
    """t3 / t8 are RIG-Video's while one of our jobs works there (user 2026-12-12): the box's gpuhold.sh stops the other
    teams' GPU services on the first take and starts them again on the last give (hosts/shared/gpuhold.sh); a job that
    runs long refreshes its turn. t7 is held all night instead (nightgpu.py). RIGVIDEO_BOX_HOLD=1 turns it on (t7's
    api.env); a box that cannot be reached never fails our job."""
    if os.environ.get("RIGVIDEO_BOX_HOLD") != "1":
        yield
        return
    import subprocess
    import threading
    ssh, cmd = {"t3": (T3, "~/rigvideo/llm/gpuhold.sh {} {}"), "t8": (T8, "gpuhold {} {}")}[box]
    hid = f"t7-{os.getpid()}-{secrets.token_hex(3)}"

    def call(what):
        try:
            subprocess.run(ssh + [cmd.format(what, hid)], capture_output=True, timeout=90)
        except (OSError, subprocess.SubprocessError):
            pass
    stop = threading.Event()

    def refresh():
        while not stop.wait(HOLD_REFRESH_S):
            call("take")
    call("take")
    threading.Thread(target=refresh, daemon=True).start()
    try:
        yield
    finally:
        stop.set()
        call("give")


# ---------------------------------------------------------------- trijya-3's GPU: the script model and the voice model take turns

T3 = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", "-i", os.environ.get("ANCHOR_VOICE_KEY", str(HOME / ".ssh" / "to_trijya3")),
      os.environ.get("ANCHOR_VOICE_HOST", "trijya-3@100.99.155.88")]


@contextlib.contextmanager
def gpu(use):
    """Hold t3's GPU for "writer" (shared: scripts run side by side) or "voice" (exclusive: waits for running scripts).
    ~/rigvideo/llm/gpu.sh on t3 loads the asked model and unloads the other.
    A waiting voice goes before scripts that come after it (2026-12-10: a steady stream of scripts kept voices waiting
    ~30 min): it holds the turnstile while it waits; a new script passes the turnstile before taking its share."""
    import subprocess
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / "t3turn.lock", "a+") as turn, open(DATA / "t3gpu.lock", "a+") as f, hold("t3"):
        fcntl.flock(turn, fcntl.LOCK_EX)                            # a voice waiting in here holds new scripts back
        if use == "writer":
            fcntl.flock(turn, fcntl.LOCK_UN)
            fcntl.flock(f, fcntl.LOCK_SH)
        else:
            fcntl.flock(f, fcntl.LOCK_EX)                           # the scripts already running finish first
            fcntl.flock(turn, fcntl.LOCK_UN)
        try:
            subprocess.run(T3 + [f"~/rigvideo/llm/gpu.sh {use}"], check=True, timeout=900, capture_output=True)
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return "-".join(s.split("-")[:5])[:40].strip("-") or "story"


def create(p):
    PROJECTS.mkdir(parents=True, exist_ok=True)
    p["id"] = f"{slug(p.get('headline'))}-{secrets.token_hex(2)}"
    d = PROJECTS / p["id"]
    d.mkdir(parents=True)
    p["createdAt"] = p["updatedAt"] = stamp()
    _write(d / "project.json", p)
    return p


def all_projects(workspace=None):
    out = []
    for d in PROJECTS.iterdir() if PROJECTS.exists() else []:
        try:
            p = json.loads((d / "project.json").read_text())
        except (OSError, json.JSONDecodeError):
            continue                                                # mid-write: the next poll has it
        if workspace is None or p.get("_workspace") == workspace:
            out.append(p)
    return sorted(out, key=lambda p: p.get("createdAt", ""), reverse=True)


def new_visuals():
    return {"keywords": [], "found": [], "photos": [], "uploads": [], "maps": [], "placed": []}


def approved(q):
    """Script approved (mutates the project): the footage page opens; voices and the footage step start (caller spawns
    voice + search)."""
    q["stage"] = "visuals"
    if q["format"] == "vo_only":
        q["edit"] = {"state": "waiting", "flow": "", "beats": []}     # the clip check runs after the search and the voices
    for s in q["versions"][q["format"]]:
        if not s.get("voice") or s["voice"]["state"] != "ready":
            s["voice"] = {"state": "making", "takes": [], "pick": None}
        q["visuals"].setdefault(s["id"], new_visuals())


def switched(q, fmt, why, by):
    """Change a story's format (mutates). Returns the job to start: "write" when that format has no script yet (it is
    approved by itself once written), else "approved" (voices + footage step for it)."""
    q["format"], q["formatWhy"] = fmt, {"by": by, "text": why, "at": stamp()}
    q.pop("render", None)
    if not q["versions"].get(fmt):
        q["stage"], q["_autoApprove"] = "script", True
        return "write"
    approved(q)
    return "approved"


def text_share(p):
    """VO only, checked edit: (share of cuts that are text shots, beats whose pictures run out). The daily run keeps
    a story VO-only when text shots <= 35% and no beat is short; else it gets an anchor."""
    beats = (p.get("edit") or {}).get("beats") or []
    cuts = [c for b in beats for c in b["cuts"]]
    short = [b["sectionId"] for b in beats if not b["cuts"] or sum(c["secs"] for c in b["cuts"]) < b["secs"] - 0.25]
    return (sum(c["kind"] == "post_or_document" for c in cuts) / max(1, len(cuts))), short


def render_hold(t=None):
    """A one-off hold on renders: DATA/render_hold_until holds an ISO time; until then no render starts (stories wait in
    the queue). It ends by itself, so the next night is normal. Set and lifted by hand (docs/HANDOFF.md, Runbook)."""
    try:
        until = dt.datetime.fromisoformat((DATA / "render_hold_until").read_text().strip())
    except (OSError, ValueError):
        return None
    return until if (t or now()) < until else None


def window():
    """The night window as "HH:MM-HH:MM" (IST): RIGVIDEO_RENDER_WINDOW, live 01:00-07:00 since 2026-12-09 (set on t7)."""
    return os.environ.get("RIGVIDEO_RENDER_WINDOW", "00:00-07:00")


def run_start(t=None):
    """When tonight's run began: the window's start today, or yesterday's before it."""
    t = t or now()
    s = dt.datetime.combine(t.date(), dt.time.fromisoformat(window().split("-")[0]), IST)
    return s if t >= s else s - dt.timedelta(days=1)


def night_done():
    """The run closed early tonight: every format reached its target (FORMAT_CAP). Marker DATA/night_done holds the
    run's start; the next night's start differs, so it opens as usual."""
    f = DATA / "night_done"
    return f.exists() and f.read_text().strip() == run_start().isoformat()


def made_tonight():
    """Final videos made since tonight's run began, by kind: "vertical" (VO only, 9:16) and "anchor" (anchor formats)."""
    out, s = {"vertical": 0, "anchor": 0}, run_start()
    for p in all_projects():
        f = public(p).get("final") or {}
        if f.get("state") == "ready" and f.get("builtAt") and dt.datetime.fromisoformat(f["builtAt"]) >= s:
            out[kind(p.get("format"))] += 1
    return out


def kind(fmt):
    return "vertical" if fmt == "vo_only" else "anchor"


def capped(fmt, made=None):
    """RIGVIDEO_FORMAT_CAP (user 2026-12-09: 10 vertical + 10 anchor, to time a full automatic run): a format that has
    made that many videos tonight renders no more; unset or 0 = no cap."""
    cap = int(os.environ.get("RIGVIDEO_FORMAT_CAP") or 0)
    return bool(cap) and (made or made_tonight())[kind(fmt)] >= cap


def in_window(t=None):
    """The night window (window()). Every GPU step (script, voice, footage search, clip check, final video, render)
    runs only inside it: by day the GPUs are other teams' (user 2026-11-30). Closed early once night_done()."""
    if t is None and night_done():
        return False
    a, b = (dt.time.fromisoformat(x) for x in window().split("-"))
    t = (t or now()).time()
    return a <= t < b if a < b else t >= a or t < b


def in_render_window(t=None):
    """Renders (anchor and VO final) start only inside the night window, and not while a render hold is on."""
    return not render_hold(t) and in_window(t)


def demo():
    """The demo switch (user 2026-12-25): DATA/demo.json {"start", "until"}, or None when off or over. It ends by itself.
    `python3 store.py demo <minutes>` / `demo off` (docs/HANDOFF.md, Runbook). It does not touch the GPUs' other users."""
    try:
        d = json.loads((DATA / "demo.json").read_text())
        d = {k: dt.datetime.fromisoformat(d[k]) for k in ("start", "until")}
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return d if d["start"] <= now() < d["until"] else None


def in_demo(p):
    """This story runs now, whatever the hour and the render hold: made by hand while the demo is on. Stories from
    before it and the daily run's keep waiting for the night."""
    d = demo()
    return bool(d) and not p.get("_daily") and dt.datetime.fromisoformat(p["createdAt"]) >= d["start"]


def demo_on(minutes):
    """On from now, or, while on, longer (its stories stay in it)."""
    start = (demo() or {}).get("start") or now().replace(microsecond=0)
    DATA.mkdir(parents=True, exist_ok=True)
    _write(DATA / "demo.json", {"start": start.isoformat(), "until": (now() + dt.timedelta(minutes=minutes)).isoformat()})


def demo_off():
    (DATA / "demo.json").unlink(missing_ok=True)


def queue_render(q, outro=True):
    """Into the night render queue (mutates): an editor's Continue / Render, or a daily-run story by itself."""
    q["stage"], q["_queuedAt"] = "render", stamp()
    q["extras"] = {"outro": outro}                                 # the DNL outro after the last part (on unless switched off)
    q["render"] = {"projectId": q["id"], "state": "queued", "queuePosition": 0, "percent": 0, "etaIso": None}


def final_fp(p):
    """VO only: what the final 9:16 video is made of (every cut and every picked voice). A different value = the video
    on Review is out of date and is made again. None while there is nothing to make."""
    e = p.get("edit") or {}
    if p.get("format") != "vo_only" or e.get("state") != "ready" or not e.get("beats"):
        return None
    secs = p["versions"]["vo_only"]
    if any((s.get("voice") or {}).get("state") != "ready" for s in secs):
        return None
    parts = [[b["sectionId"], b["secs"], [[c["src"].get("youtubeId"), c["src"].get("start"), c["secs"], c["kind"]] + ([c["sound"]] if "sound" in c else [])
              for c in b["cuts"]]]
             for b in e["beats"]] + [s["voice"]["pick"] for s in secs]
    return hashlib.sha1(json.dumps(parts).encode()).hexdigest()[:12]


ACCOUNTS = ("youtube", "instagram", "facebook")


def post_to(p):
    """The accounts this story's video goes to (user 2026-12-11: ticked on the Post card). Untouched: every account for
    a 9:16 video, only YouTube for an anchor (16:9) one."""
    vo = p.get("format") == "vo_only"
    want = {"youtube": True, "instagram": vo, "facebook": vo, **(p.get("postTo") or {})}
    return [k for k in ACCOUNTS if want.get(k)]


def post_description(p):
    """The YouTube description (user 2026-12-09): what the story is about, written by the script model
    (`ytSummary`, worker.describe), else the article's opening, then the link to the full story. Both formats.
    "Read the full story: <link>" is the line DNL's CMS maps the video to its story by."""
    s = p.get("ytSummary")
    if not s:                                                       # the article's opening, without markdown
        raw = "\n".join(l for l in ((p.get("source") or {}).get("text") or "").splitlines() if not l.lstrip().startswith("#"))
        raw = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"[*_`>]+", "", raw))
        text = " ".join(raw.split())
        s = " ".join(re.split(r"(?<=[.!?])\s+", text)[:2])[:400] or p.get("headline", "")
    link = (p.get("source") or {}).get("url") or ""
    return s + (f"\n\nRead the full story: {link}" if link else "")


def public(p):
    """What the site sees: the Project without private keys. VO only: `final.stale` when the edit or a voice changed
    since the final video was made."""
    out = {k: v for k, v in p.items() if not k.startswith("_")}
    lib = p.get("_library")
    if lib and not out.get("final"):                              # an anchor video finished before finals were recorded
        out["final"] = {"state": "ready", "video": lib["video"], "poster": lib["poster"], "seconds": lib["seconds"]}
    if out.get("final"):
        out["final"] = {**out["final"], "stale": out["final"].get("fp") != final_fp(p)}
    return out


# ---------------------------------------------------------------- users and sessions

def users():
    try:
        return json.loads((DATA / "users.json").read_text())
    except (OSError, json.JSONDecodeError):
        return []


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()


def check_password(email, password):
    u = next((u for u in users() if u["email"] == email.strip().lower()), None)
    if u and hmac.compare_digest(u["hash"], _hash(password, u["salt"])):
        return u
    return None


def _secret():
    f = DATA / "session.key"
    if not f.exists():
        DATA.mkdir(parents=True, exist_ok=True)
        f.write_text(secrets.token_hex(32))
        f.chmod(0o600)
    return f.read_text().strip().encode()


def session_token(uid):
    exp = int(now().timestamp()) + 30 * 86400
    msg = f"{uid}.{exp}"
    return msg + "." + hmac.new(_secret(), msg.encode(), "sha256").hexdigest()


def session_user(token):
    try:
        uid, exp, sig = (token or "").rsplit(".", 2)
    except ValueError:
        return None
    good = hmac.new(_secret(), f"{uid}.{exp}".encode(), "sha256").hexdigest()
    if not hmac.compare_digest(sig, good) or int(exp) < now().timestamp():
        return None
    return next((u for u in users() if u["id"] == uid), None)


def picks_at():
    return dt.time.fromisoformat(os.environ.get("RIGVIDEO_PICKS_AT", "17:00"))


def run_day(t=None):
    """The date of the next 00:00 daily run, which the picks are for: tomorrow's from RIGVIDEO_PICKS_AT (17:00 IST)."""
    t = t or now()
    return (t + dt.timedelta(days=1) if t.time() >= picks_at() else t).strftime("%Y-%m-%d")


def picks_open(t=None):
    """The picks run from 17:00 IST, so editors can change tomorrow's list before 00:00 (user 2026-12-07), and in the
    night window. The picks are the one GPU step allowed by day: t3's script model, unloaded when they are done."""
    t = t or now()
    return t.time() >= picks_at() or in_window(t)


def removed_picks(ws):
    """DNL picks taken off the list by an editor: for everyone, and the daily run skips them (user 2026-12-07)."""
    try:
        return json.loads((DATA / "removed_picks" / f"{ws}.json").read_text())
    except (OSError, json.JSONDecodeError):
        return []


def save_removed_picks(ws, ids):
    (DATA / "removed_picks").mkdir(parents=True, exist_ok=True)
    _write(DATA / "removed_picks" / f"{ws}.json", [str(x)[:20] for x in ids][-500:])


def prefs(uid):
    try:
        return json.loads((DATA / "prefs" / f"{uid}.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {"defaults": {"format": "anchor_vo", "length": 60, "captions": "file", "aiLabel": True, "outro": True}, "hiddenPicks": []}


def save_prefs(uid, data):
    (DATA / "prefs").mkdir(parents=True, exist_ok=True)
    _write(DATA / "prefs" / f"{uid}.json", data)


def adduser(email, name, role, workspace, password):
    """Pre-made accounts (no sign-up yet): python store.py adduser <email> <name> <admin|editor> <workspace> (password on stdin)."""
    us = [u for u in users() if u["email"] != email.lower()]
    salt = secrets.token_hex(16)
    us.append({"id": "u" + secrets.token_hex(4), "email": email.lower(), "name": name, "role": role, "workspaceId": workspace,
               "salt": salt, "hash": _hash(password, salt)})
    DATA.mkdir(parents=True, exist_ok=True)
    _write(DATA / "users.json", us)
    (DATA / "users.json").chmod(0o600)


if __name__ == "__main__":
    if sys.argv[1:2] == ["adduser"]:
        adduser(*sys.argv[2:6], sys.stdin.readline().rstrip("\n"))
        print("ok")
    elif sys.argv[1:2] == ["demo"] and len(sys.argv) == 3:
        demo_off() if sys.argv[2] == "off" else demo_on(int(sys.argv[2]))
        print(f"demo on until {demo()['until']:%d %b %H:%M} IST" if demo() else "demo off")
    else:                                                           # self-check of sessions and passwords
        DATA = pathlib.Path(os.environ.get("TMPDIR", "/tmp")) / f"store-check-{secrets.token_hex(3)}"
        PROJECTS = DATA / "projects"
        adduser("a@b.c", "A", "admin", "dnl", "pw one")
        assert check_password("A@B.C ", "pw one") and not check_password("a@b.c", "pw two")
        uid = users()[0]["id"]
        assert session_user(session_token(uid))["id"] == uid
        t = session_token(uid)
        assert session_user(t[:-1] + ("1" if t[-1] == "0" else "0")) is None and session_user("x") is None
        p = create({"headline": "Floods hit Nepal", "_workspace": "dnl"})
        update(p["id"], lambda q: q.update(stage="script"))
        job(p["id"], "write", state="running", progress=0.5)
        assert read(p["id"])["_jobs"]["write"]["progress"] == 0.5
        job(p["id"], "write", state=None)
        assert "write" not in read(p["id"])["_jobs"] and "_jobs" not in public(read(p["id"]))
        T = lambda h: dt.datetime(2026, 11, 23, h, 30, tzinfo=IST)
        assert in_render_window(T(0)) and in_render_window(T(6)) and not in_render_window(T(7)) and not in_render_window(T(23))
        (DATA / "render_hold_until").write_text(T(7).isoformat())                    # held until 07:30: nothing tonight
        assert not in_render_window(T(0)) and not in_render_window(T(6)) and render_hold(T(6))
        assert render_hold(T(8)) is None and in_render_window(dt.datetime(2026, 11, 24, 1, 0, tzinfo=IST))   # next night normal
        (DATA / "render_hold_until").unlink()
        assert in_render_window(T(0))
        c = lambda k, s=3.0: {"kind": k, "secs": s}
        e = {"format": "vo_only", "edit": {"beats": [{"sectionId": "b1", "secs": 6.0, "cuts": [c("footage"), c("post_or_document")]},
                                                     {"sectionId": "b2", "secs": 7.0, "cuts": [c("footage"), c("footage")]}]}}
        assert text_share(e) == (0.25, ["b2"])
        q = {"format": "vo_only", "versions": {"vo_only": [{"id": "b1"}], "anchor_vo": []}, "visuals": {}, "stage": "visuals"}
        assert switched(q, "anchor_vo", "why", "auto") == "write" and q["stage"] == "script" and q["_autoApprove"]
        q["versions"]["anchor_vo"] = [{"id": "s1"}]
        assert switched(q, "vo_only", "back", "editor") == "approved" and q["stage"] == "visuals" and q["formatWhy"]["by"] == "editor"
        print("store ok")
