"""The demo switch (user 2026-12-25): for a few hours, by day, stories made after it is switched on run at once, script
to final video. Every other story, and the daily run, keeps waiting for the night."""
import datetime as dt

import pytest

import app as api
import store
import worker
from conftest import at_stage, new_story
from test_day_stop import procs, working  # noqa: F401
from test_resume import one_tick

NOON = dt.datetime(2026, 12, 26, 12, 0, tzinfo=store.IST)


@pytest.fixture
def clock(monkeypatch):
    t = [NOON]
    monkeypatch.setattr(store, "now", lambda: t[0])
    return t


@pytest.fixture
def demo(clock):
    """An old story waiting since before the demo, then the demo on for 3 h."""
    old = at_stage("render")
    clock[0] += dt.timedelta(minutes=5)
    store.demo_on(180)
    clock[0] += dt.timedelta(minutes=5)
    return old


def test_only_stories_made_during_the_demo_run_by_day(demo, clock):
    new, daily = new_story(), new_story(_daily="2026-12-26")
    assert not store.in_window()
    assert store.in_demo(new) and not store.in_demo(demo) and not store.in_demo(daily)
    clock[0] += dt.timedelta(hours=3)
    assert not store.in_demo(new) and not store.demo()                # it ends by itself


def test_off_broken_or_missing_means_no_demo(clock):
    p = new_story()
    assert not store.in_demo(p)
    store.demo_on(60)
    (store.DATA / "demo.json").write_text("garbage")
    assert not store.in_demo(p)
    store.demo_on(60)
    assert store.in_demo(new_story())
    store.demo_off()
    assert not store.demo()


def test_switching_it_on_again_makes_it_longer_and_keeps_its_stories(demo, clock):
    p = new_story()
    clock[0] += dt.timedelta(minutes=170)
    store.demo_on(60)
    clock[0] += dt.timedelta(minutes=30)
    assert store.in_demo(p) and not store.in_demo(demo)


def test_the_gate_opens_for_the_demo_story_and_not_for_the_others(demo, monkeypatch):
    new = new_story()
    monkeypatch.setattr(worker, "PID", new["id"])
    worker.wait_for_night("write")                                    # returns at once
    assert store.read(new["id"])["_jobs"]["write"]["night"]

    class Slept(Exception):
        pass

    def sleep(s):
        raise Slept
    monkeypatch.setattr(worker.time, "sleep", sleep)
    monkeypatch.setattr(worker, "PID", demo["id"])
    with pytest.raises(Slept):
        worker.wait_for_night("check")


def test_its_render_goes_first_despite_a_render_hold_and_the_others_stay_queued(demo, clock, monkeypatch, spawned):
    (store.DATA / "render_hold_until").write_text("2026-12-31T07:30:00+05:30")
    one_tick(monkeypatch)
    assert spawned == []
    new = at_stage("render", fmt="anchor_vo")                         # by day it is past LAST_ANCHOR too
    assert api.view(new)["render"]["queuePosition"] == 0 and "waitNote" not in api.view(new)["render"]
    assert "waitNote" in api.view(demo)["render"]
    one_tick(monkeypatch)
    assert spawned == [(new["id"], "render", ())] and store.read(demo["id"])["render"]["state"] == "queued"


def test_the_day_stop_leaves_the_demo_story_alone_until_the_demo_ends(demo, clock, procs, spawned):  # noqa: F811
    live, killed, _ = procs
    p = working("check", 4201, live)
    api.stop_by_day()
    assert killed == [] and spawned == []
    clock[0] += dt.timedelta(hours=3)
    api.stop_by_day()
    assert killed == [4201] and spawned == [(p["id"], "check", ("beat2",))]


def test_the_desk_says_a_demo_is_on(demo, ed, clock):
    assert ed.get("/api/desk").json()["demo"] is True
    store.demo_off()
    assert ed.get("/api/desk").json()["demo"] is False
