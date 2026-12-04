"""Night reliability (docs/reliability/NIGHT_RUN_CONTRACT.md). The watchdog stops a job only when NOTHING moves for
STALL_MIN (no CPU in its processes or the service it waits on, no log, no progress), never by a clock: a slow job that
keeps working runs as long as it needs; one waiting its turn is never judged. Stuck once = stopped and started again;
stuck twice = failed with the reason. And a command whose wrapper leaves a child holding the output pipe ends when the
command ends (the 2026-12-03 night: a finished check "ran" until 07:00)."""
import importlib.util
import pathlib
import subprocess
import time

import pytest

import app as api
import store
import worker
from conftest import new_story

REAL_POPEN = subprocess.Popen                       # conftest stops real processes; the pipe tests need them
ROOT = pathlib.Path(__file__).resolve().parents[1]
MIN = 60


@pytest.fixture
def box(monkeypatch):
    """One fake worker process (pid 500) whose CPU ticks the test sets; kill_tree / spawn recorded."""
    state = {"cpu": 0, "io": 0, "wchan": "do_wait", "killed": [], "spawned": []}
    monkeypatch.setattr(api, "WATCH", {})
    monkeypatch.setattr(api, "alive", lambda pid: pid == 500 and 500 not in state["killed"])
    monkeypatch.setattr(api, "_procs", lambda: {500: (1, 500, state["cpu"], state["wchan"], state["io"])})
    monkeypatch.setattr(api, "_cmd", lambda pid: "")
    monkeypatch.setattr(api, "kill_tree", lambda pid: state["killed"].append(pid))
    monkeypatch.setattr(api, "end_render", lambda p: None)
    monkeypatch.setattr(api, "spawn", lambda pid, job, *a: (state["spawned"].append((job, a)),
                                                            store.job(pid, job, state="running", os_pid=500, night="x")))
    return state


def at_work(job="check", **extra):
    p = new_story()
    store.job(p["id"], job, state="running", os_pid=500, night="2026-12-05T00:10:00+05:30", note="Checking shot 3", **extra)
    return p["id"]


def ticks(n, t0=1_000_000, step=MIN, each=None):
    for i in range(n):
        if each:
            each(i)
        api.watchdog(t0 + i * step)


def test_a_quiet_job_is_stopped_and_started_again_once_then_failed(box):
    pid = at_work()
    ticks(int(api.STALL_MIN) + 2)
    assert box["killed"] == [500] and box["spawned"] == [("check", ())]
    assert store.read(pid)["_jobs"]["check"]["stalls"] == 1
    box["killed"].clear()
    ticks(int(api.STALL_MIN) + 2, t0=2_000_000)
    j = store.read(pid)["_jobs"]["check"]
    assert box["killed"] == [500] and j["state"] == "failed" and "No progress" in j["error"]


def test_a_slow_job_that_keeps_working_is_never_stopped(box):
    at_work()
    tick = __import__("os").sysconf("SC_CLK_TCK")
    ticks(10 * int(api.STALL_MIN), each=lambda i: box.update(cpu=i * tick))     # 1 CPU s a minute, for hours
    assert box["killed"] == []


def test_a_slow_download_is_never_stopped(box):
    at_work()                                                     # no CPU to speak of, no output: only its file grows
    ticks(10 * int(api.STALL_MIN), each=lambda i: box.update(io=i * 300_000))
    assert box["killed"] == []


def test_a_job_writing_its_log_is_never_stopped(box):
    pid = at_work()
    log = store.pdir(pid) / "log.txt"
    ticks(5 * int(api.STALL_MIN), each=lambda i: log.open("a").write("."))
    assert box["killed"] == []


def test_a_stale_waiting_note_does_not_hide_a_stuck_job(box):
    pid = at_work()                                    # 2026-12-04 sim: a check that had the lock still said "Waiting"
    store.job(pid, "check", note="Waiting its turn (another story's clip check, a render or a footage search)")
    ticks(int(api.STALL_MIN) + 2)
    assert box["killed"] == [500]


def test_a_job_blocked_on_a_lock_is_never_stopped(box):
    at_work()
    box["wchan"] = "flock_lock_inode_wait"
    ticks(5 * int(api.STALL_MIN))
    assert box["killed"] == []


def test_a_job_still_before_the_night_gate_is_not_judged(box):
    p = new_story()
    store.job(p["id"], "check", state="running", os_pid=500, note="Waiting for the night")
    store.job(p["id"], "check", night=None)
    ticks(5 * int(api.STALL_MIN))
    assert box["killed"] == []


# ---------------------------------------------------------------- the leftover that held the pipe

WRAPPER = "sleep 300 & echo started; exit 0"      # the wrapper exits, its child keeps our stdout open


def test_run_ends_when_its_command_ends_though_a_leftover_holds_the_pipe(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)
    monkeypatch.setattr(worker, "log", lambda *a: None)
    t = time.time()
    assert worker.run(["bash", "-c", WRAPPER]) == ["started"]
    assert time.time() - t < 10


@pytest.mark.parametrize("where", ["worker", "backend"])
def test_a_timeout_kills_the_wrapper_and_what_it_started(monkeypatch, where):
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)
    if where == "worker":
        rg = lambda cmd, timeout: worker.run_group(cmd, timeout=timeout, capture_output=True, text=True)
    else:
        spec = importlib.util.spec_from_file_location("bproc", ROOT / "footage/backend/app/core/proc.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        rg = m.run_group
    t = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        rg(["bash", "-c", "sleep 300 & sleep 300"], timeout=1)
    assert time.time() - t < 10


def test_a_waiting_render_goes_before_new_searches():
    """flock has no queue: a render waiting behind a search must not be overtaken by searches that come later."""
    import threading
    order, first_in = [], threading.Event()

    def search(name, hold):
        with store.search_turn():
            order.append(name)
            first_in.set()
            time.sleep(hold)

    a = threading.Thread(target=search, args=("search A", 0.6))
    a.start()
    first_in.wait(5)

    def render():
        with store.render_turn():
            order.append("render")
    r = threading.Thread(target=render)
    r.start()
    time.sleep(0.2)                                    # the render is now waiting for search A
    b = threading.Thread(target=search, args=("search B", 0))
    b.start()
    for t in (a, r, b):
        t.join(5)
    assert order == ["search A", "render", "search B"]


@pytest.fixture
def vp(monkeypatch):
    """vo_pick without its image libraries (cv2/numpy are only on t7): only vlm() is exercised."""
    import sys
    import types
    for m in ("cv2", "numpy"):
        monkeypatch.setitem(sys.modules, m, sys.modules.get(m) or types.ModuleType(m))
    monkeypatch.syspath_prepend(str(ROOT / "studio-app/pipeline/tools/footage/vo"))
    sys.modules.pop("vo_pick", None)
    import vo_pick
    monkeypatch.setattr(vo_pick.time, "sleep", lambda s: None)
    return vo_pick


class _Ans:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body


def test_a_vision_outage_of_minutes_is_waited_out(vp, monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(1)
        if len(calls) <= 8:                                         # 2026-12-04 sim: a 4-min outage failed the story
            raise OSError("HTTP Error 503: Service Unavailable")
        return _Ans(b'{"choices": [{"message": {"content": "{\\"ok\\": true}"}}]}')
    monkeypatch.setattr(vp.urllib.request, "urlopen", urlopen)
    assert vp.vlm([{"type": "text", "text": "x"}]) == {"ok": True}


def test_a_garbled_answer_is_not_waited_on(vp, monkeypatch):
    calls = []
    monkeypatch.setattr(vp.urllib.request, "urlopen", lambda req, timeout: calls.append(1) or _Ans(b"not json"))
    with pytest.raises(RuntimeError, match="no usable answer"):
        vp.vlm([{"type": "text", "text": "x"}])
    assert len(calls) == len(vp.VLM)


def test_a_resumed_render_frees_its_comfyui_first(spawned, monkeypatch):
    ended = []
    monkeypatch.setattr(api, "end_render", lambda p: ended.append(p["id"]))      # its ComfyUI + paused tenants
    p = new_story()
    store.update(p["id"], lambda q: q.update(render={"state": "rendering"}))
    store.job(p["id"], "render", state="running", os_pid=999999999)
    assert api.resume(store.read(p["id"]), "render", {"state": "running"}) and ended == [p["id"]]


def test_a_footage_search_that_moves_says_so_in_its_log(monkeypatch):
    """2026-12-04 sim: a slow search (backend waiting on YouTube, no CPU here) was killed as stuck: poll saw the
    progress but wrote nothing the watchdog looks at."""
    clock, said = [0.0], []
    monkeypatch.setattr(worker.time, "time", lambda: clock[0])
    monkeypatch.setattr(worker.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(worker, "log", said.append)
    monkeypatch.setattr(worker, "blocked_check", lambda c, svp: None)
    n = {"i": 0}

    class C:
        def get(self, url):
            n["i"] += 1
            kw = {"id": "k", "status": "searching", "progress": "", "videos": [{"analyzed": True}] * (n["i"] // 5)}
            return type("R", (), {"json": lambda self: {"segments": [{"keywords": [kw]}], "status": "x", "clips": []}})()
    worker.poll(C(), "sv", lambda x: n["i"] > 100, every=8)        # ~13 min of a video every 40 s
    assert len(said) >= 10 and all("moving" in x for x in said)
