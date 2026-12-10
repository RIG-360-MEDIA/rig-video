"""Instagram (user 2026-12-10): with its keys on the machine, a video that goes public on YouTube goes up as a Reel too,
with the same title and description; never twice; an Instagram failure never undoes the YouTube post; Instagram's
errors never carry the token."""
import io
import json
import urllib.error

import pytest

import app as api
import instagram
import store
import worker
from conftest import at_stage


@pytest.fixture
def keys(tmp_path, monkeypatch):
    k = tmp_path / "instagram.json"
    k.write_text(json.dumps({"user_id": "17841", "token": "SECRET-TOKEN", "host": "graph.facebook.com"}))
    monkeypatch.setattr(instagram, "KEYS", k)
    return k


@pytest.fixture
def ig(monkeypatch, keys):
    """A fake Instagram: records containers made and publishes."""
    seen = {"containers": 0, "published": [], "fail": False}

    def container(video, text, log=print):
        seen["containers"] += 1
        seen["caption"] = text
        return f"C{seen['containers']}"

    def publish(cid, log=print):
        if seen["fail"]:
            raise instagram.Refused("Instagram refused it (400): Media upload has failed")
        seen["published"].append(cid)
        return {"id": "M1", "url": "https://www.instagram.com/reel/abc/"}
    monkeypatch.setattr(instagram, "container", container)
    monkeypatch.setattr(instagram, "publish", publish)
    return seen


def youtube_posted(fmt="vo_only"):
    p = at_stage("done", fmt=fmt)
    return store.update(p["id"], lambda q: q.setdefault("posts", {}).update(
        youtube={"state": "posted", "title": "Floods in Nepal", "description": "Ten died.\n\nRead the full story: https://x"}))


def test_not_connected_without_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram, "KEYS", tmp_path / "none.json")
    assert not instagram.connected() and api.platforms() == ("youtube",)


def test_connected_with_keys(keys):
    assert instagram.connected() and api.platforms() == ("youtube", "instagram")


def test_reel_with_the_youtube_text_and_never_twice(ig):
    p = youtube_posted()
    worker.step_instagram(p)
    q = store.read(p["id"])["posts"]["instagram"]
    assert q["state"] == "posted" and q["url"].startswith("https://www.instagram.com/") and q["containerId"] == "C1"
    assert ig["caption"] == "Floods in Nepal\n\nTen died.\n\nRead the full story: https://x"
    worker.step_instagram(store.read(p["id"]))                      # already posted: nothing more
    assert ig["containers"] == 1 and ig["published"] == ["C1"]


def test_a_retry_reuses_the_container(ig):
    p = youtube_posted()
    ig["fail"] = True
    with pytest.raises(worker.Say):
        worker.step_instagram(p)
    q = store.read(p["id"])["posts"]["instagram"]
    assert q["state"] == "failed" and "Media upload has failed" in q["error"] and q["containerId"] == "C1"
    ig["fail"] = False
    worker.step_instagram(store.read(p["id"]))
    assert ig["containers"] == 1 and store.read(p["id"])["posts"]["instagram"]["state"] == "posted"


def test_needs_the_youtube_text_first(ig):
    p = at_stage("done")
    with pytest.raises(worker.Say):
        worker.step_instagram(p)
    assert ig["containers"] == 0


def test_instagram_failure_leaves_youtube_posted(ig, monkeypatch):
    p = youtube_posted()
    store.update(p["id"], lambda q: q["posts"]["youtube"].update(state="posting", videoId="Y1", queued=True,
                                                                 sent=["Floods in Nepal", "Ten died.\n\nRead the full story: https://x"]))
    import types
    fake = types.SimpleNamespace(NEEDS=(), _token=lambda: "t", approve=lambda *a: None)
    monkeypatch.setitem(__import__("sys").modules, "orchestrator.publish", fake)
    monkeypatch.setattr(__import__("orchestrator"), "publish", fake, raising=False)
    monkeypatch.setenv("YT_BULLETIN_PLAYLIST_ID", "PL")
    monkeypatch.setattr(worker.common, "load_env", lambda: None)
    ig["fail"] = True
    worker.step_post(store.read(p["id"]), "youtube")
    q = store.read(p["id"])["posts"]
    assert q["youtube"]["state"] == "posted" and q["instagram"]["state"] == "failed"


def test_post_to_instagram_from_the_site(ed, spawned, keys):
    p = youtube_posted()
    r = ed.post(f"/api/projects/{p['id']}/post", json={"platform": "instagram", "title": "Floods in Nepal", "description": "d"})
    assert r.status_code == 200 and r.json()["posts"]["instagram"]["state"] == "posting"
    assert spawned[-1] == (p["id"], "post", ("instagram",))


def test_public_on_instagram_cannot_be_remade():
    p = at_stage("done")
    store.update(p["id"], lambda q: q.setdefault("posts", {}).update(instagram={"state": "posted"}))
    assert "Instagram" in api.finished_why(store.read(p["id"]))


def test_long_caption_is_cut_on_a_word():
    c = instagram.caption("T", "word " * 1000)
    assert len(c) <= instagram.CAPTION_MAX and c.endswith("...")


def test_errors_never_carry_the_token(monkeypatch):
    def boom(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 400, "Bad", {}, io.BytesIO(b'{"error": {"message": "Invalid parameter"}}'))
    monkeypatch.setattr(instagram.urllib.request, "urlopen", boom)
    with pytest.raises(instagram.Refused) as e:
        instagram.call("GET", "https://graph.instagram.com/v27.0/me", {"access_token": "SECRET-TOKEN"})
    assert "Invalid parameter" in str(e.value) and "SECRET" not in str(e.value)
