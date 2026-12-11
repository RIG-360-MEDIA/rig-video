"""User 2026-12-09: the YouTube description says what the story is about (written by the script model) and links the
full story, for both formats; tonight's run stops each format at RIGVIDEO_FORMAT_CAP videos, and the whole night once
every format is there."""
import datetime as dt

import app as api
import store
import worker
from conftest import at_stage

URL = "https://democracynewslive.com/news/floods-abc"


def test_description_is_the_story_and_its_link_for_both_formats():
    for fmt in ("vo_only", "anchor_vo"):
        p = at_stage("done", fmt=fmt)
        store.update(p["id"], lambda q: (q["source"].update(url=URL, text="Floods hit Kathmandu on Monday. Ten died. More rain is due."),
                                          q.update(ytSummary="Floods in Kathmandu killed ten people on Monday.")))
        d = api.post_text(store.read(p["id"]))[1]
        assert d == f"Floods in Kathmandu killed ten people on Monday.\n\nRead the full story: {URL}"
        assert "AI" not in d and "anchor" not in d.lower()


def test_without_the_models_summary_the_articles_opening_is_used():
    p = at_stage("done")
    store.update(p["id"], lambda q: q["source"].update(url=URL, text="Floods hit Kathmandu on Monday. Ten died. More rain is due."))
    assert api.post_text(store.read(p["id"]))[1].startswith("Floods hit Kathmandu on Monday. Ten died.\n\nRead the full story")


def test_describe_saves_the_models_summary(monkeypatch):
    p = at_stage("done")
    monkeypatch.setattr(store, "gpu", lambda use: __import__("contextlib").nullcontext())
    monkeypatch.setattr(worker.writer, "ask", lambda *a, **k: {"summary": "  Ten died in   Kathmandu floods. "})
    worker.describe(store.read(p["id"]))
    assert store.read(p["id"])["ytSummary"] == "Ten died in Kathmandu floods."
    monkeypatch.setattr(worker.writer, "ask", lambda *a, **k: (_ for _ in ()).throw(OSError("t3 down")))
    q = at_stage("done")
    worker.describe(store.read(q["id"]))                             # trouble: no summary, no crash
    assert "ytSummary" not in store.read(q["id"])


def made(fmt, at):
    p = at_stage("done", fmt=fmt)
    store.update(p["id"], lambda q: q.update(final={"state": "ready", "builtAt": at.isoformat(), "fp": store.final_fp(q)}))
    return p


def test_a_format_at_its_cap_renders_no_more_and_the_night_closes_when_all_are(monkeypatch):
    monkeypatch.setenv("RIGVIDEO_RENDER_WINDOW", "01:00-12:00")
    monkeypatch.setenv("RIGVIDEO_FORMAT_CAP", "2")
    t = dt.datetime(2026, 12, 10, 5, 0, tzinfo=store.IST)
    monkeypatch.setattr(store, "now", lambda: t)
    assert store.run_start() == dt.datetime(2026, 12, 10, 1, 0, tzinfo=store.IST)
    made("vo_only", t - dt.timedelta(hours=10))                     # last night's: not counted
    made("vo_only", t - dt.timedelta(hours=2)); made("vo_only", t - dt.timedelta(hours=1))
    assert store.made_tonight() == {"vertical": 2, "anchor": 0}
    assert store.capped("vo_only") and not store.capped("anchor_vo") and not store.capped("anchor_only")
    monkeypatch.delenv("RIGVIDEO_FORMAT_CAP")
    assert not store.capped("vo_only")                              # no cap set: nothing stops
    assert store.in_window()
    (store.DATA / "night_done").write_text(store.run_start().isoformat())
    assert not store.in_window() and store.in_window(t)             # closed tonight; a given time is still just the clock
    monkeypatch.setattr(store, "now", lambda: t + dt.timedelta(days=1))
    assert store.in_window()                                        # the next night opens as usual


def test_start_render_skips_a_capped_format(monkeypatch, spawned):
    monkeypatch.setenv("RIGVIDEO_RENDER_WINDOW", "01:00-12:00")
    monkeypatch.setenv("RIGVIDEO_FORMAT_CAP", "1")
    t = dt.datetime(2026, 12, 10, 5, 0, tzinfo=store.IST)
    monkeypatch.setattr(store, "now", lambda: t)
    made("vo_only", t - dt.timedelta(hours=1))
    v = at_stage("render", fmt="vo_only")
    a = at_stage("render", fmt="anchor_vo")
    for x in (v, a):
        store.update(x["id"], lambda q: q.setdefault("render", {}).update(state="queued", queuedAt=t.isoformat()))
    api.start_render()
    assert [s[:2] for s in spawned if s[1] == "render"] == [(a["id"], "render")] and a["id"] != v["id"]


def test_once_the_9_16s_are_full_the_rest_become_anchor_stories(monkeypatch, spawned):
    monkeypatch.setenv("RIGVIDEO_RENDER_WINDOW", "01:00-12:00")
    monkeypatch.setenv("RIGVIDEO_FORMAT_CAP", "1")
    t = dt.datetime(2026, 12, 10, 5, 0, tzinfo=store.IST)
    monkeypatch.setattr(store, "now", lambda: t)
    waiting = at_stage("render", fmt="vo_only", _daily="2026-12-10", formatWhy={"by": "auto", "text": "", "at": "", "decided": True})
    store.update(waiting["id"], lambda q: q.setdefault("render", {}).update(state="queued"))
    api.vertical_full_to_anchor()
    assert store.read(waiting["id"])["format"] == "vo_only" and spawned == []    # not full yet: nothing changes
    made("vo_only", t - dt.timedelta(hours=1))
    api.vertical_full_to_anchor()
    q = store.read(waiting["id"])
    assert q["format"] == "anchor_vo" and "target" in q["formatWhy"]["text"] and q["formatWhy"]["decided"]
    assert "render" not in q and [s[1] for s in spawned] in (["write"], ["voice", "search"])


def test_decide_type_gives_an_anchor_once_the_9_16s_are_full(monkeypatch):
    monkeypatch.setenv("RIGVIDEO_RENDER_WINDOW", "01:00-12:00")
    monkeypatch.setenv("RIGVIDEO_FORMAT_CAP", "1")
    t = dt.datetime(2026, 12, 10, 5, 0, tzinfo=store.IST)
    monkeypatch.setattr(store, "now", lambda: t)
    monkeypatch.setattr(worker, "start_job", lambda *a: None)
    made("vo_only", t - dt.timedelta(hours=1))
    p = at_stage("visuals", fmt="vo_only", _daily="2026-12-10", formatWhy={"by": "auto", "text": "", "at": "", "decided": False})
    monkeypatch.setattr(store, "text_share", lambda p: (0.1, []))   # would have stayed 9:16
    worker.decide_type(store.read(p["id"]))
    q = store.read(p["id"])
    assert q["format"] == "anchor_vo" and "target is reached" in q["formatWhy"]["text"]


def test_writer_limits_come_from_the_environment(monkeypatch):
    import importlib
    import writer
    monkeypatch.setenv("RIGVIDEO_WRITER_FIRST_TOKEN_S", "300")
    monkeypatch.setenv("RIGVIDEO_WRITER_MIN_TPS", "0.5")
    w = importlib.reload(writer)
    assert (w.FIRST_TOKEN_S, w.MIN_TPS) == (300.0, 0.5)
    monkeypatch.delenv("RIGVIDEO_WRITER_FIRST_TOKEN_S"); monkeypatch.delenv("RIGVIDEO_WRITER_MIN_TPS")
    w = importlib.reload(writer)
    assert (w.FIRST_TOKEN_S, w.MIN_TPS) == (45, 6)


def test_a_placeholder_summary_is_not_used(monkeypatch):
    p = at_stage("done")
    monkeypatch.setattr(store, "gpu", lambda use: __import__("contextlib").nullcontext())
    monkeypatch.setattr(worker.writer, "ask", lambda *a, **k: {"summary": "..."})
    worker.describe(store.read(p["id"]))
    assert "ytSummary" not in store.read(p["id"]) and '"..."' not in worker.DESCRIBE


def test_the_description_is_written_with_the_script_not_at_upload(monkeypatch):
    """2026-12-10: uploads asked t3 for the description at night and held it against scripts and voices; it is now
    written right after the script, while the script model holds t3 anyway (no second turn on t3)."""
    p = at_stage("script")
    turns, asked = [], []
    import contextlib

    @contextlib.contextmanager
    def gpu(use):
        turns.append(use)
        yield
    monkeypatch.setattr(store, "gpu", gpu)
    monkeypatch.setattr(worker, "_write", lambda q: None)
    monkeypatch.setattr(worker.writer, "ask", lambda *a, **k: asked.append(1) or {"summary": "Floods in Kathmandu killed ten people on Monday."})
    worker.step_write(store.read(p["id"]))
    assert turns == ["writer"] and asked and store.read(p["id"])["ytSummary"].startswith("Floods in Kathmandu")
