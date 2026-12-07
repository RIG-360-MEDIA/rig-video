"""Evening picks (user 2026-12-07): from 17:00 IST tonight's picks are made, so editors can change them before 00:00.
t3's model is unloaded when they are done; an editor's change picks again; the 00:00 run skips removed picks."""
import datetime as dt
import json

import app as api
import store
import worker
from conftest import signed_in, write_selection
from test_resume import one_tick


def at(day, hour, minute=0):
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=store.IST)


def test_picks_window_and_the_run_they_are_for():
    assert not store.picks_open(at(7, 16, 59)) and store.picks_open(at(7, 17)) and store.picks_open(at(8, 3))
    assert not store.picks_open(at(8, 7))
    assert store.run_day(at(7, 16, 59)) == "2026-12-07"
    assert store.run_day(at(7, 17)) == "2026-12-08" and store.run_day(at(8, 0, 5)) == "2026-12-08"


def selection_run(monkeypatch, t):
    """step_selection with t3 and the DNL database faked: returns (t3 calls, exclude passed)."""
    monkeypatch.setattr(store, "now", lambda: t)
    calls, seen = [], {}
    import contextlib

    @contextlib.contextmanager
    def gpu(use):
        calls.append(use)
        yield
    monkeypatch.setattr(store, "gpu", gpu)
    import types, sys
    fake = types.ModuleType("orchestrator.select_stories")
    fake.select = lambda src, log, exclude: seen.update(exclude=exclude) or {"picks": [], "reserves": []}
    monkeypatch.setitem(sys.modules, "orchestrator.select_stories", fake)
    monkeypatch.setattr(sys.modules.get("orchestrator") or types.ModuleType("orchestrator"), "select_stories", fake, raising=False)
    worker.step_selection()
    return calls, seen["exclude"]


def test_evening_picks_are_for_tonight_and_unload_t3(monkeypatch):
    calls, _ = selection_run(monkeypatch, at(7, 17, 1))
    assert (store.DATA / "selection" / "2026-12-08.json").exists()
    assert calls == ["writer", "voice"]                             # loaded, then unloaded for other teams


def test_night_picks_keep_the_model_for_the_scripts(monkeypatch):
    calls, _ = selection_run(monkeypatch, at(8, 0, 1))
    assert calls == ["writer"]


def test_picks_leave_out_made_and_removed_events(monkeypatch):
    picks, _ = write_selection(["Old story", "Removed one", "Fresh"], day="2026-12-05")
    store.create({"headline": "Old story", "_workspace": "dnl", "_pick": picks[0]})
    store.save_removed_picks("dnl", [picks[1]])
    _, exclude = selection_run(monkeypatch, at(7, 17, 1))
    assert {e[:8] for e in exclude} == {picks[0], picks[1]}


def test_a_removal_is_for_everyone_picks_again_and_the_run_skips_it(monkeypatch, spawned):
    monkeypatch.setattr(store, "now", lambda: at(7, 18))
    picks, reserves = write_selection(["A", "B"], ["R"], day="2026-12-08")
    ed, other = signed_in(), signed_in("ana@rig.test")
    assert ed.put("/api/prefs", json={"hiddenPicks": [picks[0]]}).status_code == 200
    assert (store.DATA / "selection" / "repick").exists()
    seen = [x["id"] for x in other.get("/api/desk").json()["picks"]]
    assert picks[0] not in seen and reserves[0] in seen           # gone for the other editor too; the reserve fills in
    monkeypatch.setattr(store, "now", lambda: at(8, 0, 1))
    monkeypatch.setenv("RIGVIDEO_DAILY_AUTO", "0")
    started = api.daily_start()
    made = {store.read(p)["_pick"] for p in started}
    assert made == {picks[1]}


def test_the_monitor_picks_again_on_a_change(monkeypatch, spawned):
    monkeypatch.setattr(store, "now", lambda: at(7, 18))
    write_selection(["A"], day="2026-12-08")
    (store.DATA / "selection" / "repick").touch()
    monkeypatch.delenv("RIGVIDEO_NO_SELECTION")
    monkeypatch.setattr(api, "monitor", api.monitor)
    started = []

    class P:
        def poll(self):
            return None
    monkeypatch.setattr(api.subprocess, "Popen", lambda args, **k: started.append(args[-1]) or P())
    monkeypatch.setattr(api.monitor, "sel", None, raising=False)
    one_tick(monkeypatch)
    assert started == ["selection"] and not (store.DATA / "selection" / "repick").exists()


def test_bring_back_counts_only_todays_removals(monkeypatch):
    monkeypatch.setattr(store, "now", lambda: at(7, 18))
    store.save_removed_picks("dnl", ["oldoldol"])                   # removed on an earlier day
    picks, _ = write_selection(["A", "B"], day="2026-12-08")
    ed = signed_in()
    ed.put("/api/prefs", json={"hiddenPicks": [picks[0]]})
    assert ed.get("/api/desk").json()["hiddenPicks"] == [picks[0]]
    ed.put("/api/prefs", json={"hiddenPicks": []})                  # Bring back
    assert store.removed_picks("dnl") == ["oldoldol"]               # the old removal still keeps that event out


def test_the_picks_gate_opens_at_17_00_other_steps_at_00_00(monkeypatch):
    t = [at(7, 9)]
    monkeypatch.setattr(store, "now", lambda: t[0])
    waited = []

    def sleep(s):
        waited.append(t[0].hour)
        t[0] += dt.timedelta(hours=4)
    monkeypatch.setattr(worker.time, "sleep", sleep)
    monkeypatch.setattr(worker, "PID", None)
    worker.wait_for_night("selection")
    assert waited == [9, 13] and t[0].hour == 17                    # 09:00, 13:00, through at 17:00
    t[0], waited[:] = at(7, 17), []
    worker.wait_for_night("write")
    assert t[0].hour == 1 and t[0].day == 8                         # a script still waits for the night
