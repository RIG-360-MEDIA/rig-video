"""The desk is polled every 3 s (user 2026-12-10: "the site is taking too long to load"): it reads the story files once
per poll (not once per queued story), its JSON goes gzipped, and video files never do (they must stay seekable)."""
import store
from conftest import at_stage


def test_queue_positions_and_one_read_per_poll(ed, monkeypatch):
    a, b, c = (at_stage("render") for _ in range(3))
    for i, p in enumerate((a, b, c)):                               # queued in this order
        store.update(p["id"], lambda q, i=i: q.update(_queuedAt=f"2026-12-10T0{i}:00:00"))
    reads = []
    real = store.all_projects
    monkeypatch.setattr(store, "all_projects", lambda *x, **k: reads.append(1) or real(*x, **k))
    d = ed.get("/api/desk").json()
    pos = {p["id"]: p["render"]["queuePosition"] for p in d["projects"]}
    assert [pos[a["id"]], pos[b["id"]], pos[c["id"]]] == [0, 1, 2]
    assert [r["queuePosition"] for r in d["queue"]] == [0, 1, 2]
    assert len(reads) <= 2                                          # was one more per queued story (17 on 2026-12-10)


def test_desk_is_gzipped_files_are_not(ed):
    for _ in range(3):
        at_stage("render")
    r = ed.get("/api/desk", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip" and r.json()["projects"]
    p = at_stage("done")
    f = store.pdir(p["id"]) / "media" / "final.mp4"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b"\0" * 50000)
    v = ed.get(f"/files/{p['id']}/media/final.mp4", headers={"Accept-Encoding": "gzip"})
    assert v.status_code in (200, 206) and v.headers.get("content-encoding") is None
