"""Facebook (user 2026-12-10): with the Page's keys (and its "facebook" flag) on the machine, a video that goes public on
YouTube goes up on the DNL Page too: a 9:16 video of up to 90 s as a Reel, the anchor videos as Page videos; never
twice, a retry never sends the file again; a failure there never undoes YouTube or Instagram."""
import json
import sys
import types

import pytest

import app as api
import facebook
import instagram
import store
import worker
from conftest import at_stage


@pytest.fixture
def keys(tmp_path, monkeypatch):
    k = tmp_path / "instagram.json"
    k.write_text(json.dumps({"user_id": "17841", "page_id": "6699", "token": "SECRET", "host": "graph.facebook.com", "facebook": True}))
    monkeypatch.setattr(instagram, "KEYS", k)
    return k


@pytest.fixture
def fb(monkeypatch, keys):
    seen = {"reels": 0, "videos": 0, "published": 0, "fail_publish": False}

    def reel_upload(video, log=print):
        seen["reels"] += 1
        return f"R{seen['reels']}"

    def page_video(video, title, text, log=print):
        seen["videos"] += 1
        seen["title"] = title
        return f"V{seen['videos']}"

    def reel_publish(vid, text):
        if seen["fail_publish"]:
            raise instagram.Refused("Facebook refused it (400): try later")
        seen["published"] += 1
        seen["text"] = text

    monkeypatch.setattr(facebook, "reel_upload", reel_upload)
    monkeypatch.setattr(facebook, "page_video", page_video)
    monkeypatch.setattr(facebook, "reel_publish", reel_publish)
    monkeypatch.setattr(facebook, "wait", lambda vid, log=print: f"https://www.facebook.com/reel/{vid}")
    return seen


def youtube_posted(fmt="vo_only", seconds=53):
    p = at_stage("done", fmt=fmt)
    return store.update(p["id"], lambda q: (q["final"].update(seconds=seconds), q.setdefault("posts", {}).update(
        youtube={"state": "posted", "title": "Floods in Nepal", "description": "Ten died.\n\nRead the full story: https://x"})))


def test_connected_only_with_the_facebook_flag(keys):
    assert facebook.connected() and "facebook" in api.platforms()
    keys.write_text(json.dumps({"user_id": "1", "page_id": "6699", "token": "t"}))     # Instagram only
    assert not facebook.connected() and api.platforms() == ("youtube", "instagram")


def test_short_916_goes_up_as_a_reel_once(fb):
    p = youtube_posted()
    worker.step_facebook(p)
    q = store.read(p["id"])["posts"]["facebook"]
    assert q["state"] == "posted" and q["kind"] == "reel" and q["url"].endswith("/R1")
    assert fb["text"] == "Floods in Nepal\n\nTen died.\n\nRead the full story: https://x"
    worker.step_facebook(store.read(p["id"]))
    assert fb["reels"] == 1 and fb["published"] == 1 and fb["videos"] == 0


def test_anchor_and_long_916_go_up_as_page_videos(fb):
    worker.step_facebook(youtube_posted("anchor_vo", 70))
    worker.step_facebook(youtube_posted("vo_only", 120))           # longer than a Reel may be
    assert fb["videos"] == 2 and fb["reels"] == 0 and fb["title"] == "Floods in Nepal"


def test_a_retry_never_sends_the_file_again(fb):
    p = youtube_posted()
    fb["fail_publish"] = True
    with pytest.raises(worker.Say):
        worker.step_facebook(p)
    q = store.read(p["id"])["posts"]["facebook"]
    assert q["state"] == "failed" and q["videoId"] == "R1"
    fb["fail_publish"] = False
    worker.step_facebook(store.read(p["id"]))
    assert fb["reels"] == 1 and store.read(p["id"])["posts"]["facebook"]["state"] == "posted"


def test_reel_shape_rule():
    assert facebook.is_reel(1080, 1920, 53) and not facebook.is_reel(1920, 1080, 53) and not facebook.is_reel(1080, 1920, 120)


def test_youtube_post_then_instagram_and_facebook_each_on_its_own(fb, monkeypatch):
    p = youtube_posted()
    store.update(p["id"], lambda q: q["posts"]["youtube"].update(state="posting", videoId="Y1", queued=True,
                                                                 sent=["Floods in Nepal", "Ten died.\n\nRead the full story: https://x"]))
    fake = types.SimpleNamespace(NEEDS=(), _token=lambda: "t", approve=lambda *a: None)
    monkeypatch.setitem(sys.modules, "orchestrator.publish", fake)
    monkeypatch.setattr(sys.modules["orchestrator"], "publish", fake, raising=False)
    monkeypatch.setenv("YT_BULLETIN_PLAYLIST_ID", "PL")
    monkeypatch.setattr(worker.common, "load_env", lambda: None)

    def ig_fails(video, text, log=print):
        raise instagram.Refused("Instagram refused it (400): no")
    monkeypatch.setattr(instagram, "container", ig_fails)
    worker.step_post(store.read(p["id"]), "youtube")
    q = store.read(p["id"])["posts"]
    assert q["youtube"]["state"] == "posted" and q["instagram"]["state"] == "failed" and q["facebook"]["state"] == "posted"


def test_post_to_facebook_from_the_site(ed, spawned, keys):
    p = youtube_posted()
    r = ed.post(f"/api/projects/{p['id']}/post", json={"platform": "facebook", "title": "Floods in Nepal", "description": "d"})
    assert r.status_code == 200 and spawned[-1] == (p["id"], "post", ("facebook",))


def test_public_on_facebook_cannot_be_remade():
    p = at_stage("done")
    store.update(p["id"], lambda q: q.setdefault("posts", {}).update(facebook={"state": "posted"}))
    assert "Facebook" in api.finished_why(store.read(p["id"]))
