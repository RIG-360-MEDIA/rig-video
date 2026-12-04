"""07:00 hard stop (user 2026-12-01): a job still at work on a GPU when the night window closes is stopped and goes back
in line for 00:00 (a render to the queue, any other job started again to wait); a job already waiting is left alone.
The night of 2026-11-30 a render and a 12-hour transcription ran on to 13:30 because one started at night "finished"."""
import datetime as dt

import pytest

import app as api
import store
import worker
from conftest import at_stage, new_story


@pytest.fixture
def procs(monkeypatch):
    """Fake live processes: os_pid -> alive; stopping one (its process group, or its whole tree) records it."""
    live, killed, ran = set(), [], []
    monkeypatch.setattr(api, "alive", lambda pid: pid in live)

    def kill(pid, sig=None):
        live.discard(pid)
        killed.append(pid)
    monkeypatch.setattr(api.os, "killpg", kill)
    monkeypatch.setattr(api, "kill_tree", kill, raising=False)    # the night-reliability API stops the whole tree
    monkeypatch.setattr(api.subprocess, "run", lambda cmd, **k: ran.append(cmd))
    return live, killed, ran


def working(job, pid_os, live, night=True, **extra):
    p = new_story()
    store.update(p["id"], lambda q: q.update(**extra))
    store.job(p["id"], job, state="running", os_pid=pid_os, args=["beat2"] if job == "check" else [],
              **({"night": "2026-12-01T00:10:00+05:30"} if night else {}))
    live.add(pid_os)
    return p


def test_a_check_at_work_at_07_00_is_stopped_and_waits_for_the_next_night(procs, spawned):
    live, killed, _ = procs
    p = working("check", 4101, live)
    api.stop_by_day()
    assert killed == [4101] and spawned == [(p["id"], "check", ("beat2",))]      # started again with its own args


def test_a_job_already_waiting_for_the_night_is_left_alone(procs, spawned):
    live, killed, _ = procs
    working("search", 4102, live, night=False)
    api.stop_by_day()
    assert killed == [] and spawned == []


def test_a_render_goes_back_to_the_queue_and_paused_tenants_come_back_now(procs, spawned):
    live, killed, ran = procs
    p = working("render", 4103, live, night=False, stage="render", render={"state": "rendering", "percent": 40},
                final={"state": "building", "progress": 0.5, "note": "Framing shot 3 of 9"})
    rec = store.pdir(p["id"]) / "render" / "a1" / "paused.json"
    rec.parent.mkdir(parents=True)
    rec.write_text("{}")
    api.stop_by_day()
    q = store.read(p["id"])
    assert killed == [4103] and spawned == [] and "render" not in q["_jobs"]
    assert q["render"]["state"] == "queued" and "resumes" not in q["render"] and "night" in q["final"]["note"]
    assert any("ain.py --listen 0.0.0.0 --port 8199" in " ".join(c) for c in ran)                   # ComfyUI killed
    assert any(c[-2:] == ["restore", str(rec)] for c in ran)                      # tenants restored now, not in 5 h


def test_post_is_never_stopped(procs, spawned):
    live, killed, _ = procs
    working("post", 4104, live)
    api.stop_by_day()
    assert killed == []


def test_the_gate_marks_a_job_at_work(monkeypatch):
    p = at_stage("visuals")
    store.job(p["id"], "check", state="running")
    monkeypatch.setattr(store, "now", lambda: dt.datetime(2026, 12, 1, 1, 0, tzinfo=store.IST))
    monkeypatch.setattr(worker, "PID", p["id"])
    worker.wait_for_night("check")
    assert store.read(p["id"])["_jobs"]["check"]["night"]


def test_the_monitor_stops_work_only_outside_the_window(monkeypatch):
    calls = []
    monkeypatch.setattr(api, "stop_by_day", lambda: calls.append(1))

    class Stop(Exception):
        pass

    def tick(inside):
        monkeypatch.setattr(store, "in_window", lambda t=None: inside)
        monkeypatch.setattr(api.monitor, "day_t", 0, raising=False)
        monkeypatch.setattr(api.time, "sleep", lambda s: (_ for _ in ()).throw(Stop()))
        with pytest.raises(Stop):
            api.monitor()
    tick(True)
    assert calls == []
    tick(False)
    assert calls == [1]


def test_vo_search_limit_matches_the_checker():
    """The VO search asks the footage backend for no speech-to-text past the checker's own video length limit."""
    import re
    src = (store.pathlib.Path(__file__).resolve().parents[1] / "studio-app/pipeline/tools/footage/vo/vo_pick.py").read_text()
    assert int(re.search(r"^MAX_VIDEO_S = (\d+)", src, re.M)[1]) == worker.VO_MAX_S
