"""The night-window pipeline (user 2026-11-30): nothing runs on the GPUs outside 00:00-07:00 IST, not even the script;
every GPU step asked for by day waits for the window; the daily run starts at 00:00; a daily story goes from the clip
check straight into the render queue (no editor stop); posting stays the editor's. Own picks added by day wait on the
desk for the next run."""
import datetime as dt

import pytest

import app as api
import store
import worker
from conftest import ARTICLE, at_stage, jobs, make_user, signed_in, write_selection


def at(day, hour, minute=0):
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=store.IST)


def clock(monkeypatch, t):
    monkeypatch.setattr(store, "now", lambda: t)


# ------------------------------------------------------------------ the window

def test_window_is_the_night_and_a_render_hold_stops_only_renders():
    assert store.in_window(at(28, 0)) and store.in_window(at(28, 6, 59)) and not store.in_window(at(28, 7))
    assert not store.in_window(at(28, 12)) and not store.in_window(at(28, 23, 59))
    (store.DATA / "render_hold_until").write_text(at(28, 7).isoformat())
    assert store.in_window(at(28, 1)) and not store.in_render_window(at(28, 1))


def test_a_step_asked_for_by_day_waits_for_00_00(monkeypatch):
    p = at_stage("visuals")
    store.job(p["id"], "check", state="running")
    t = {"now": at(28, 22, 58)}
    monkeypatch.setattr(store, "now", lambda: t["now"])
    slept = []

    def sleep(s):                                                   # each minute of waiting moves the clock on
        slept.append(s)
        t["now"] += dt.timedelta(seconds=s)
    monkeypatch.setattr(worker.time, "sleep", sleep)
    monkeypatch.setattr(worker, "PID", p["id"])
    worker.wait_for_night("check")
    assert t["now"] >= at(29, 0) and t["now"] < at(29, 0, 2) and len(slept) == 62
    assert "night run" in store.read(p["id"])["_jobs"]["check"]["note"]


def test_inside_the_window_a_step_starts_at_once(monkeypatch):
    clock(monkeypatch, at(29, 3))
    monkeypatch.setattr(worker.time, "sleep", lambda s: pytest.fail("waited inside the window"))
    worker.wait_for_night("voice")


@pytest.mark.parametrize("step,gated", [("write", True), ("voice", True), ("search", True), ("check", True),
                                        ("final", True), ("render", False), ("post", False)])
def test_every_gpu_step_goes_through_the_gate(monkeypatch, step, gated):
    p = at_stage("visuals")
    order = []
    monkeypatch.setattr(worker, "wait_for_night", lambda kind: order.append("wait"))
    fake = lambda *a, **k: order.append(step)
    for name in ("step_write", "step_voice", "step_search", "step_check", "step_final", "step_render", "step_post"):
        monkeypatch.setattr(worker, name, fake)
    monkeypatch.setattr(worker.sys, "argv", ["worker.py", step, p["id"]] + (["youtube"] if step == "post" else []))
    worker.main()
    assert order == (["wait", step] if gated else [step])


def test_the_picks_run_waits_for_the_window_too(monkeypatch):
    order = []
    monkeypatch.setattr(worker, "wait_for_night", lambda kind: order.append("wait"))
    monkeypatch.setattr(worker, "step_selection", lambda: order.append("selection"))
    monkeypatch.setattr(worker.sys, "argv", ["worker.py", "selection"])
    worker.main()
    assert order == ["wait", "selection"]


def test_ai_rewrite_is_refused_by_day(ed, spawned, monkeypatch):
    clock(monkeypatch, at(28, 15))
    monkeypatch.setattr(store, "gpu", lambda use: pytest.fail("the script model was asked by day"))
    p = at_stage("script", fmt="anchor_vo")
    r = ed.post(f"/api/projects/{p['id']}/rewrite", json={"scope": "all"})
    assert r.status_code == 409 and "00:00-07:00" in r.json()["detail"]


# ------------------------------------------------------------------ no editor stop: checked -> render queue

def daily(fmt="vo_only", **extra):
    return at_stage("visuals", fmt=fmt, _daily="2026-11-29", formatWhy={"by": "auto", "text": "", "at": "", "decided": True}, **extra)


def test_a_checked_vo_story_queues_its_own_render(started_log):
    p = daily()
    worker.queue_daily(p["id"], anchor=False)
    q = store.read(p["id"])
    assert q["stage"] == "render" and q["render"]["state"] == "queued" and q["extras"] == {"outro": True} and q["_autoQueued"]
    assert api.queue()[0]["id"] == p["id"]


def test_queued_once_only_a_remake_goes_back_to_the_editors(started_log):
    p = daily()
    worker.queue_daily(p["id"], anchor=False)
    store.update(p["id"], lambda q: (q.pop("render"), q.update(stage="review")))     # Remake: back to Review
    worker.queue_daily(p["id"], anchor=False)                                         # a later re-check
    assert "render" not in store.read(p["id"])


def test_a_story_given_an_anchor_waits_for_its_anchor_check(started_log):
    p = daily("anchor_vo")
    worker.queue_daily(p["id"], anchor=False)                       # the VO check that gave it the anchor
    assert "render" not in store.read(p["id"])
    worker.queue_daily(p["id"], anchor=True)                        # the anchor story's own check
    assert store.read(p["id"])["render"]["state"] == "queued"


@pytest.mark.parametrize("change", [
    lambda q: q.pop("_daily"),                                                         # an editor's own story
    lambda q: q["formatWhy"].pop("decided"),                                           # type not decided yet
    lambda q: q["versions"]["vo_only"][0].update(voice={"state": "failed"}),           # a voice failed
    lambda q: q["edit"].update(state="failed"),                                        # the check failed
])
def test_not_queued_when_an_editor_is_needed(started_log, change):
    p = daily()
    store.update(p["id"], change)
    worker.queue_daily(p["id"], anchor=False)
    assert "render" not in store.read(p["id"])


@pytest.fixture
def started_log(monkeypatch):
    monkeypatch.setattr(worker, "start_job", lambda *a: pytest.fail("no job is started by queueing"))


# ------------------------------------------------------------------ the daily run at 00:00 and own picks

def marker(day):
    (store.DATA / "daily").mkdir(parents=True, exist_ok=True)
    (store.DATA / "daily" / f"{day}.json").write_text("{}")


def own(c):
    return [p for p in c.get("/api/desk").json()["picks"] if p.get("own")]


def test_the_daily_run_starts_once_the_nights_picks_exist(spawned, monkeypatch):
    make_user(role="admin")
    clock(monkeypatch, at(29, 0, 3))
    assert api.daily_start() == []                                  # 00:03: the picks run has not finished yet
    write_selection(["A", "B"])
    assert len(api.daily_start()) == 2 and jobs(spawned) == ["write", "write"]


def test_own_pick_added_by_day_waits_for_tomorrows_run(ed, spawned, monkeypatch):
    make_user("boss@rig.test", role="admin")
    clock(monkeypatch, at(28, 15))
    marker("2026-11-28")                                            # tonight's run already happened
    r = ed.post("/api/picks", json={"kind": "text", "text": ARTICLE}).json()
    assert r["started"] is None and spawned == [] and "00:00" in r["pick"]["waiting"]
    assert api.daily_start() == [] and spawned == []                # today's run does not take it
    assert [p["id"] for p in own(ed)] == [r["pick"]["id"]]          # on the desk all day, removable
    clock(monkeypatch, at(29, 0, 5))
    assert [p["id"] for p in own(ed)] == [r["pick"]["id"]]
    assert len(api.daily_start()) == 1 and jobs(spawned) == ["write"] and own(ed) == []   # the 00:00 run starts it
    assert store.all_projects()[0]["_daily"] == "2026-11-29"


def test_own_pick_added_before_the_run_starts_with_it(ed, spawned, monkeypatch):
    clock(monkeypatch, at(29, 0, 1))                                # 00:01, the picks run still going
    r = ed.post("/api/picks", json={"kind": "text", "text": ARTICLE}).json()
    assert r["started"] is None and own(ed)[0]["waiting"]
    assert len(api.daily_start()) == 1 and jobs(spawned) == ["write"]


def test_a_pick_waiting_for_tomorrow_can_be_used_or_removed(ed, monkeypatch):
    clock(monkeypatch, at(28, 15))
    marker("2026-11-28")
    pid = ed.post("/api/picks", json={"kind": "text", "text": ARTICLE}).json()["pick"]["id"]
    ana = signed_in("ana@rig.test")
    assert ana.delete(f"/api/picks/{pid}").status_code == 200 and own(ed) == []


def test_the_window_moved_to_0100_follows_the_setting_everywhere(ed, spawned, monkeypatch):
    """User 2026-12-09: the night window starts at 01:00. It is one setting; the gate, the API's messages, the desk's
    text and t7's GPU claim all follow it."""
    monkeypatch.setenv("RIGVIDEO_RENDER_WINDOW", "01:00-07:00")
    assert not store.in_window(at(28, 0, 30)) and store.in_window(at(28, 1)) and not store.in_window(at(28, 7))
    clock(monkeypatch, at(28, 15))
    p = at_stage("script", fmt="anchor_vo")
    r = ed.post(f"/api/projects/{p['id']}/rewrite", json={"scope": "all"})
    assert r.status_code == 409 and "01:00-07:00" in r.json()["detail"]
    assert ed.get("/api/desk").json()["nightWindow"] == "01:00-07:00"
    marker("2026-11-28")
    pick = ed.post("/api/picks", json={"kind": "text", "text": ARTICLE}).json()["pick"]
    assert "01:00" in pick["waiting"]


def test_an_anchor_story_whose_voices_finish_after_its_check_is_queued(started_log):
    """2026-12-10: three anchor stories had their check done before their voices; nothing queued them all night."""
    p = daily("anchor_vo")
    worker.recheck_changed(store.read(p["id"]))                     # voices done, no anchor check yet: it waits
    assert "render" not in store.read(p["id"])
    store.update(p["id"], lambda q: q.update(anchorEdit={"beats": []}))
    worker.recheck_changed(store.read(p["id"]))                     # voices done after the check: queued now
    assert store.read(p["id"])["render"]["state"] == "queued"
