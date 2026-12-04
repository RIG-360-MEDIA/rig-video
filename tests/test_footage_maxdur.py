"""Footage backend: a search line may carry "maxdur:N" (the VO search sends the checker's 2400 s). A longer video then
gets no speech-to-text (2026-12-01: a 12-hour stream held the one transcription slot all night and every other search
timed out behind it) and is not cached as captionless; without the option nothing changes. The backend's own
packages (pydantic-settings, its database) are stubbed; nothing reaches YouTube."""
import asyncio
import pathlib
import sys
import types

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[1] / "footage" / "backend"


@pytest.fixture
def tr(monkeypatch):
    """The backend's package is also called `app` (as the API the other tests import): it stands in for the test only."""
    pkg = types.ModuleType("app")
    pkg.__path__ = [str(BACKEND / "app")]
    settings = types.SimpleNamespace(ytdlp_bin="yt-dlp", youtube_api_key="", ytdlp_youtube_cookies_file=None)
    core = types.ModuleType("app.core")
    core.db = types.SimpleNamespace(fetch_one=lambda *a: None, execute=lambda *a: None)
    stubs = {"app": pkg, "app.core": core, "app.core.db": core.db,
             "app.core.config": types.SimpleNamespace(settings=settings),
             "app.core.ytdlp_cookies": types.SimpleNamespace(cookies_args=None),
             "app.core.proc": types.SimpleNamespace(run_group=None),
             "app.search": types.SimpleNamespace(youtube=None), "app.search.youtube": None}
    for name, mod in stubs.items():
        monkeypatch.setitem(sys.modules, name, mod)
    for name in ("app.footage", "app.footage.transcript", "app.footage.search"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import app.footage.search as search
    import app.footage.transcript as transcript
    whispered = []
    monkeypatch.setattr(transcript, "_fetch_info", lambda vid: {"duration": DUR[vid]})      # no caption track
    monkeypatch.setattr(transcript, "_whisper_lines", lambda vid, d: whispered.append(vid) or [{"start": 0, "end": 1, "text": "x"}])
    monkeypatch.setattr(transcript, "WHISPER_MODEL", "small")
    yield transcript, search, whispered
    for name in ("app.footage", "app.footage.transcript", "app.footage.search"):
        sys.modules.pop(name, None)


DUR = {"short": 600, "stream": 42840}


def test_a_video_longer_than_maxdur_gets_no_speech_to_text(tr):
    transcript, _, whispered = tr
    t = transcript._fetch("stream", 2400)
    assert whispered == [] and t.lines == [] and t.incomplete         # incomplete: not cached as "no captions"
    assert transcript._fetch("short", 2400).lines and whispered == ["short"]


def test_without_maxdur_nothing_changes(tr):
    transcript, _, whispered = tr
    assert transcript._fetch("stream").lines and whispered == ["stream"]


def test_maxdur_is_not_sent_to_youtube(tr, monkeypatch):
    _, search, _ = tr
    asked = []
    monkeypatch.setattr(search, "_ytdlp_search", lambda q, n, after=None: asked.append((q, n, after)) or [])
    asyncio.run(search.search_videos("Benghazi port blast after:2026-11-28 limit:10 maxdur:2400", 5))
    assert asked == [("Benghazi port blast", 10, "2026-11-28")]
    assert search.MAXDUR.search("x limit:10 maxdur:2400")[1] == "2400"
