"""footage/ytdlp_node.sh, the yt-dlp every footage download and search goes through: direct first; through the WARP
proxy only when YouTube refuses the office IP AND the tunnel answers. A dead tunnel must never be tried (it stalled
every download ~175 s, 2026-11-28). A fake yt-dlp and a fake curl stand in; nothing reaches the network."""
import os
import pathlib
import subprocess

REAL = subprocess.Popen, subprocess.run   # taken before conftest's guard; restored only here, where only fake programs run

import pytest

WRAPPER = pathlib.Path(__file__).resolve().parents[1] / "footage" / "ytdlp_node.sh"
BLOCK = "ERROR: [youtube] abc: Sign in to confirm you're not a bot"


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", REAL[0])
    monkeypatch.setattr(subprocess, "run", REAL[1])
    calls = tmp_path / "calls.txt"
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    # fake yt-dlp: logs its args; FAKE_DIRECT / FAKE_PROXY = what it answers without / with --proxy ("ok" or an error line)
    (bin_ / "yt-dlp").write_text('#!/bin/bash\necho "$*" >> "$CALLS"\n'
                                 'case " $* " in *" --proxy "*) a=$FAKE_PROXY;; *) a=$FAKE_DIRECT;; esac\n'
                                 '[ "$a" = ok ] && { echo "downloaded"; exit 0; }\necho "$a" >&2; exit 1\n')
    (bin_ / "curl").write_text('#!/bin/bash\nprintf "%s" "$FAKE_PROBE"\n')        # the tunnel check's http code
    for f in bin_.iterdir():
        f.chmod(0o755)

    def go(direct, proxy="ok", probe="204"):
        env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", CALLS=str(calls), RV_YTDLP_REAL=str(bin_ / "yt-dlp"),
                   RV_YTDLP_NODE="/node", RV_WARP_PROXY="socks5h://warp:1", FAKE_DIRECT=direct, FAKE_PROXY=proxy, FAKE_PROBE=probe)
        r = subprocess.run(["bash", str(WRAPPER), "-q", "https://www.youtube.com/watch?v=abc"], env=env,
                           capture_output=True, text=True, timeout=30)
        return r, calls.read_text().splitlines() if calls.exists() else []
    return go


def test_direct_first_and_no_proxy_when_it_works(run):
    r, calls = run("ok")
    assert r.returncode == 0 and "downloaded" in r.stdout
    assert calls == ["--js-runtimes node:/node -q https://www.youtube.com/watch?v=abc"]


def test_youtube_refuses_direct_then_warp(run):
    r, calls = run(BLOCK, proxy="ok", probe="204")
    assert r.returncode == 0 and "downloaded" in r.stdout
    assert len(calls) == 2 and "--proxy" not in calls[0] and "--proxy socks5h://warp:1" in calls[1]
    assert BLOCK in r.stderr                                   # the refusal still shows in the log


@pytest.mark.parametrize("probe", ["000", ""])
def test_dead_tunnel_is_never_tried(run, probe):
    r, calls = run(BLOCK, probe=probe)
    assert r.returncode == 1 and len(calls) == 1 and BLOCK in r.stderr


def test_other_errors_are_not_retried(run):
    r, calls = run("ERROR: [youtube] abc: Video unavailable")
    assert r.returncode == 1 and len(calls) == 1 and "Video unavailable" in r.stderr


def test_warp_failure_is_reported(run):
    r, calls = run(BLOCK, proxy="ERROR: timed out")
    assert r.returncode == 1 and len(calls) == 2 and "timed out" in r.stderr
