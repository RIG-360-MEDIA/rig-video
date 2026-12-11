"""User 2026-12-11: the Post card has a tick box per account (YouTube, Instagram, Facebook); only ticked accounts get
the video. Untouched: a 9:16 video goes to all three, an anchor (16:9) one to YouTube only."""
import datetime as dt
import json

import pytest

import app as api
import instagram
import store
import worker
from conftest import at_stage


@pytest.fixture
def meta(tmp_path, monkeypatch):
    k = tmp_path / "instagram.json"
    k.write_text(json.dumps({"user_id": "1", "page_id": "2", "token": "t", "host": "graph.facebook.com", "facebook": True}))
    monkeypatch.setattr(instagram, "KEYS", k)


def ticks(c, pid, **kw):
    return c.put(f"/api/projects/{pid}/post-to", json=kw)


def test_defaults_916_all_anchor_youtube_only(ed):
    v, a = at_stage("done", fmt="vo_only"), at_stage("done", fmt="anchor_vo")
    d = {p["id"]: p["postTo"] for p in ed.get("/api/desk").json()["projects"]}
    assert d[v["id"]] == {"youtube": True, "instagram": True, "facebook": True}
    assert d[a["id"]] == {"youtube": True, "instagram": False, "facebook": False}


def test_ticks_are_saved_checked_and_public_stays_ticked(ed):
    p = at_stage("done", fmt="anchor_vo")
    assert ticks(ed, p["id"], instagram=True).json()["postTo"] == {"youtube": True, "instagram": True, "facebook": False}
    assert ticks(ed, p["id"], tiktok=True).status_code == 400 and ticks(ed, p["id"], youtube="no").status_code == 400
    store.update(p["id"], lambda q: q.setdefault("posts", {}).update(youtube={"state": "posted"}))
    assert ticks(ed, p["id"], youtube=False).status_code == 409


def post_all_ticked(c, pid):
    return c.post(f"/api/projects/{pid}/post", json={"platform": "all", "title": "Floods", "description": "d"})


def test_post_goes_to_youtube_first_when_ticked(ed, spawned, meta):
    p = at_stage("done")
    assert post_all_ticked(ed, p["id"]).status_code == 200 and spawned[-1] == (p["id"], "post", ("youtube",))


def test_youtube_unticked_posts_straight_to_the_ticked_others(ed, spawned, meta):
    p = at_stage("done")
    ticks(ed, p["id"], youtube=False, facebook=False)
    q = post_all_ticked(ed, p["id"]).json()
    assert spawned[-1] == (p["id"], "post", ("social",))
    assert q["posts"]["instagram"]["state"] == "posting" and "facebook" not in q["posts"] and "youtube" not in q["posts"]


def test_nothing_ticked_or_all_done_is_refused(ed, meta):
    p = at_stage("done")
    ticks(ed, p["id"], youtube=False, instagram=False, facebook=False)
    assert post_all_ticked(ed, p["id"]).status_code == 409
    ticks(ed, p["id"], youtube=True)
    store.update(p["id"], lambda q: q.setdefault("posts", {}).update(youtube={"state": "posted"}))
    ticks(ed, p["id"], instagram=False, facebook=False)
    assert post_all_ticked(ed, p["id"]).status_code == 409


def built(p, minutes_ago):
    t = (store.now() - dt.timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")
    return store.update(p["id"], lambda q: q["final"].update(builtAt=t))


def test_youtube_unticked_no_unlisted_upload(spawned, meta):
    p = at_stage("done")
    store.update(p["id"], lambda q: q.update(postTo={"youtube": False}))
    api.auto_post(built(p, 5))
    assert spawned == [] and "youtube" not in (store.read(p["id"]).get("posts") or {})


def test_anchor_only_without_youtube_goes_to_its_ticked_accounts_after_the_hour(spawned, meta):
    p = at_stage("done", fmt="anchor_vo")
    store.update(p["id"], lambda q: q.update(format="anchor_only", postTo={"youtube": False, "facebook": True}))
    api.auto_post(built(p, 30))
    assert spawned == []                                            # not before the hour
    api.auto_post(built(p, 61))
    q = store.read(p["id"])["posts"]
    assert spawned[-1] == (p["id"], "post", ("social",)) and q["facebook"]["auto"] and "instagram" not in q


def test_only_ticked_social_accounts_are_posted(monkeypatch, meta):
    p = at_stage("done")
    store.update(p["id"], lambda q: (q.update(postTo={"facebook": False}), q.setdefault("posts", {}).update(
        youtube={"state": "posted", "title": "T", "description": "D"})))
    called = []
    monkeypatch.setitem(worker.SOCIAL, "instagram", (lambda: True, lambda q: called.append("instagram")))
    monkeypatch.setitem(worker.SOCIAL, "facebook", (lambda: True, lambda q: called.append("facebook")))
    worker.post_social(store.read(p["id"]))
    assert called == ["instagram"]


def test_a_crash_on_one_account_marks_it_failed_and_the_other_still_goes(monkeypatch, meta):
    p = at_stage("done")
    store.update(p["id"], lambda q: q.setdefault("posts", {}).update(youtube={"state": "posted", "title": "T", "description": "D"}))
    called = []

    def boom(q):
        raise RuntimeError("network down")
    monkeypatch.setitem(worker.SOCIAL, "instagram", (lambda: True, boom))
    monkeypatch.setitem(worker.SOCIAL, "facebook", (lambda: True, lambda q: called.append("facebook")))
    worker.post_social(store.read(p["id"]))
    assert called == ["facebook"] and store.read(p["id"])["posts"]["instagram"]["state"] == "failed"
