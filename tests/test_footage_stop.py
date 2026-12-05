"""Footage backend: when the worker gives up on a search (no progress for an hour), it stops the project. Queued
keywords fail at once, running ones before their next video, and the project is marked error so the worker's retry
makes a new one (2026-12-05: retries waited on the same crawling keywords and every story failed twice)."""
import asyncio
import pathlib
import sys
import types

BACKEND = pathlib.Path(__file__).resolve().parents[1] / "footage" / "backend"


def test_a_stopped_project_stops_its_keywords(monkeypatch):
    sql = []
    pkg = types.ModuleType("app")
    pkg.__path__ = [str(BACKEND / "app")]
    db = types.SimpleNamespace(execute=lambda q, a=(): sql.append((q, a)), fetch_all=lambda *a: [],
                               fetch_one=lambda q, a=(): {"id": "k", "project_id": "p", "segment_id": "s", "text": "x"})
    stub = lambda **kw: types.SimpleNamespace(**kw)
    mods = {"app": pkg, "app.core": stub(db=db), "app.core.db": db, "app.core.config": stub(settings=stub(footage_videos_per_keyword=4)),
            "app.footage.edit_plan": stub(build_edit_plan=None, count_moments=None), "app.footage.matcher": stub(match_video=None),
            "app.footage.script_parse": stub(parse_script=None), "app.footage.transcript": stub(get_transcript=None)}
    async def found(text, n):
        return [{"video_id": "v", "title": "", "channel": "", "thumbnail_url": "", "published_at": "", "duration_seconds": 60}]
    mods["app.footage.search"] = stub(search_videos=found, MAXDUR=__import__("re").compile(r"maxdur:(\d+)"))
    for name, mod in mods.items():
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.delitem(sys.modules, "app.footage", raising=False)
    monkeypatch.delitem(sys.modules, "app.footage.runner", raising=False)
    import app.footage.runner as runner
    try:
        runner.stop_project("p")
        assert any("status='queued'" in q and a[-1] == "p" for q, a in sql)                 # queued keywords fail now
        assert any("UPDATE footage_projects SET status='error'" in q for q, _ in sql)       # the retry makes a new project
        sql.clear()
        asyncio.run(runner._process_keyword("k"))                                         # a running one: not its next video
        assert not any("relevance=?, verdict=?" in q for q, _ in sql)
        assert any("status='error'" in q and "Stopped" in a[0] for q, a in sql if a)
    finally:
        sys.modules.pop("app.footage.runner", None)
