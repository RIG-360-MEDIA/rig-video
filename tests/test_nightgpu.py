"""The night window: t7's GPU is RIG-Video's alone (user 2026-12-09). Fakes for systemctl and /proc."""
import datetime as dt
import json

import pytest

import app as api
import nightgpu
import store
from test_resume import one_tick


@pytest.fixture
def t7(monkeypatch):
    monkeypatch.setenv("RIGVIDEO_NIGHT_GPU", "1")
    up = {"collect-ollama.service", "mesh-llm.service", "collect-video-worker.timer", "vo-vision.service"}
    calls, killed, procs = [], [], []

    def sh(*cmd):
        calls.append(cmd)
        if cmd[:3] == ("systemctl", "--user", "is-active"):
            return type("R", (), {"returncode": 0 if cmd[-1] in up else 3, "stderr": ""})()
        if cmd[:3] == ("systemctl", "--user", "stop"):
            up.discard(cmd[-1])
        return type("R", (), {"returncode": 0, "stderr": ""})()
    monkeypatch.setattr(nightgpu, "sh", sh)
    monkeypatch.setattr(nightgpu, "gpu_procs", lambda: list(procs))
    monkeypatch.setattr(nightgpu.os, "kill", lambda pid, sig: killed.append((pid, sig)))
    monkeypatch.setattr(nightgpu.os, "readlink", lambda p: "/tmp")
    monkeypatch.setattr(nightgpu, "SEEN", {})
    monkeypatch.setattr(store, "now", lambda: dt.datetime(2026, 12, 10, 0, 1, tzinfo=store.IST))
    return type("T7", (), {"up": up, "calls": calls, "killed": killed, "procs": procs})


def stopped(t):
    return [c[-1] for c in t.calls if c[:3] == ("systemctl", "--user", "stop")]


def test_at_00_00_other_teams_gpu_services_stop_ours_stay(t7):
    nightgpu.claim(log=lambda *a: None)
    assert set(stopped(t7)) == {"collect-ollama.service", "mesh-llm.service", "collect-video-worker.timer"}
    assert "vo-vision.service" in t7.up
    rec = json.loads(nightgpu.record().read_text())
    assert set(rec["services"]) == set(stopped(t7))
    assert any(c[0] == "systemd-run" and "restore" in c for c in t7.calls)   # the independent 07:05 restore


def test_anything_else_that_opens_the_gpu_is_stopped(t7):
    nightgpu.claim(log=lambda *a: None)
    t7.up.add("robin-new.service")
    t7.procs += [(10, "rigvideo-api.service", "python worker.py render x"), (11, "vo-vision.service", "llama-server"),
                 (12, "robin-new.service", "ollama serve"), (13, "session-4.scope", "python train.py")]
    nightgpu.claim(log=lambda *a: None)
    assert "robin-new.service" in stopped(t7)
    assert t7.killed == [(13, nightgpu.signal.SIGTERM)]           # ours (10, 11) untouched
    nightgpu.claim(log=lambda *a: None)
    assert t7.killed[-1] == (13, nightgpu.signal.SIGKILL)         # still there a tick later
    assert set(json.loads(nightgpu.record().read_text())["services"]) >= {"robin-new.service"}


def test_services_stop_once_a_night(t7):
    nightgpu.claim(log=lambda *a: None)
    n = len(t7.calls)
    nightgpu.claim(log=lambda *a: None)
    assert not [c for c in t7.calls[n:] if c[0] == "systemd-run"]


def test_07_00_brings_them_back(t7, monkeypatch):
    nightgpu.claim(log=lambda *a: None)
    nightgpu.release(log=lambda *a: None)
    assert any(c[-2:] == ("restore", str(nightgpu.record())) for c in t7.calls if "gpu.py" in " ".join(c))


def test_the_monitor_claims_in_the_window_and_releases_by_day(t7, monkeypatch, spawned):
    seen = []
    monkeypatch.setattr(nightgpu, "claim", lambda: seen.append("claim"))
    monkeypatch.setattr(nightgpu, "release", lambda: seen.append("release"))
    monkeypatch.setattr(api, "stop_by_day", lambda: None)
    for k in ("gpu_t", "day_t"):
        monkeypatch.setattr(api.monitor, k, 0, raising=False)
    one_tick(monkeypatch)
    assert seen == ["claim"]
    monkeypatch.setattr(store, "now", lambda: dt.datetime(2026, 12, 10, 7, 1, tzinfo=store.IST))
    one_tick(monkeypatch)
    assert seen == ["claim", "release"]


def test_off_switch(t7, monkeypatch):
    monkeypatch.setenv("RIGVIDEO_NIGHT_GPU", "0")
    nightgpu.claim(log=lambda *a: None)
    assert t7.calls == [] and not nightgpu.record().exists()
