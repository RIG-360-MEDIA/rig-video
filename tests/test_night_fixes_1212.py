"""Night of 2026-12-12: t8 froze at 03:34 IST and every footage judge call waited 600 s x 3 before Groq (searches
crawled, the queued renders never got the machine). Also: our own processes started by hand count as ours on t7, and a
description from the article's opening carries no markdown."""
import pathlib
import sys
import types

import pytest

import nightgpu
import store
from conftest import at_stage

BACKEND = pathlib.Path(__file__).resolve().parents[1] / "footage" / "backend"


@pytest.fixture
def pool(monkeypatch):
    """footage/backend/app/core/groq_pool.py with groq and openai stood in for."""
    class Timeout(Exception):
        pass
    openai = types.SimpleNamespace(APIConnectionError=Timeout, APITimeoutError=Timeout, OpenAI=lambda **k: object())
    groq = types.SimpleNamespace(Groq=lambda api_key: f"groq:{api_key}", RateLimitError=type("RL", (Exception,), {}))
    pkg = types.ModuleType("app")
    pkg.__path__ = [str(BACKEND / "app")]
    core = types.ModuleType("app.core")
    core.__path__ = [str(BACKEND / "app" / "core")]
    settings = types.SimpleNamespace(groq_api_keys=["k1"])
    for name, mod in {"openai": openai, "groq": groq, "app": pkg, "app.core": core,
                      "app.core.config": types.SimpleNamespace(settings=settings)}.items():
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setenv("LLM_BASE_URL", "http://t8:11610/v1")
    sys.modules.pop("app.core.groq_pool", None)
    import importlib
    gp = importlib.import_module("app.core.groq_pool")
    yield gp, Timeout
    sys.modules.pop("app.core.groq_pool", None)


def test_a_dead_local_server_is_skipped_for_ten_minutes(pool):
    gp, Timeout = pool
    tried = []

    def judge(client):
        tried.append("local" if not str(client).startswith("groq") else "groq")
        if tried[-1] == "local":
            raise Timeout("Request timed out.")
        return "ok"
    assert gp.call_rotating(judge) == "ok" and tried == ["local", "groq"]
    assert gp.call_rotating(judge) == "ok" and tried == ["local", "groq", "groq"]   # straight to Groq now
    gp._down_until[0] = 0                                           # ten minutes later: the local server is tried again
    gp.call_rotating(judge)
    assert tried[-2:] == ["local", "groq"]


def test_our_processes_started_by_hand_are_ours():
    assert nightgpu.ours("/home/trijya-7/.cache/anchor-tools/bin/python /home/trijya-7/anchor-studio/rigvideo/server/worker.py check x")
    assert nightgpu.ours("./llama-server -m /home/trijya-7/vo_check/models/qwen.gguf")
    assert not nightgpu.ours("/home/trijya-7/rig-grow-engine/.venv/bin/python main.py --port 8189")


def test_the_articles_opening_has_no_markdown():
    p = at_stage("done")
    store.update(p["id"], lambda q: (q.pop("ytSummary", None), q["source"].update(
        url="https://democracynewslive.com/x",
        text="## Floods in Nepal\n\n**Floods** hit [Kathmandu](https://x.y) on Monday. Ten died. More rain is due.")))
    d = store.post_description(store.read(p["id"]))
    assert d.startswith("Floods hit Kathmandu on Monday. Ten died.") and "#" not in d and "*" not in d and "](" not in d
