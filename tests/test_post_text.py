"""User 2026-12-10: the Post card shows the title and description and they can be edited there. Saved text is what
Post, Post all and the automatic posts use; a video waiting on YouTube gets it when made public; public = locked."""
import app as api
import store
from conftest import at_stage


def put(c, pid, **kw):
    return c.put(f"/api/projects/{pid}/post", json={"title": "Floods in Nepal", "description": "Ten died.", **kw})


def test_saved_text_is_the_default_everywhere(ed):
    p = at_stage("done")
    q = put(ed, p["id"], title="  Floods   in Nepal ").json()
    assert q["postText"]["title"] == "Floods in Nepal" and q["postText"]["description"] == "Ten died."
    d = ed.get(f"/api/projects/{p['id']}/post").json()
    assert (d["title"], d["description"]) == ("Floods in Nepal", "Ten died.")
    assert api.post_text(store.read(p["id"])) == ("Floods in Nepal", "Ten died.")


def test_waiting_upload_gets_the_new_text_public_one_is_locked(ed):
    p = at_stage("done")
    store.update(p["id"], lambda q: q.setdefault("posts", {}).update(
        youtube={"state": "awaiting", "videoId": "Y1", "title": "old", "description": "old"},
        instagram={"state": "posted", "title": "old", "description": "old"}))
    put(ed, p["id"], title="New title")
    q = store.read(p["id"])["posts"]
    assert q["youtube"]["title"] == "New title" and q["instagram"]["title"] == "old"     # public stays as posted
    store.update(p["id"], lambda q: q["posts"]["youtube"].update(state="posted"))
    assert put(ed, p["id"], title="Later").status_code == 409


def test_refusals(ed):
    p = at_stage("done")
    assert put(ed, p["id"], title="   ").status_code == 400
    assert len(put(ed, p["id"], title="x" * 300).json()["postText"]["title"]) == 100


def test_post_all_uses_the_saved_text(ed, spawned):
    p = at_stage("done")
    put(ed, p["id"], title="Edited title", description="Edited description")
    r = ed.post("/api/post-all", json={"ids": [p["id"]]}).json()
    yt = store.read(p["id"])["posts"]["youtube"]
    assert r["posted"] == [p["id"]] and (yt["title"], yt["description"]) == ("Edited title", "Edited description")
