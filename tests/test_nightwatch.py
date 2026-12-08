"""t8's night watch (hosts/t8/vision/nightwatch.sh, user 2026-12-08): t7 down 3 checks in a row -> wake-on-LAN, again
only after 15 min; nothing outside 23:50-07:10 IST; our t8 vision model is started if it is off. Run with every
address pointed at closed local ports and fakes for PowerShell and systemctl."""
import json
import os
import pathlib
import socket
import subprocess

import pytest

SCRIPT = pathlib.Path(__file__).parent.parent / "hosts/t8/vision/nightwatch.sh"
POPEN = subprocess.Popen                                            # taken before conftest blocks real processes: this test runs the script


def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def watch(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "ps").write_text(f"#!/bin/sh\necho woke >> {tmp_path}/woke\n")
    (bin_ / "systemctl").write_text(f"#!/bin/sh\necho \"$*\" >> {tmp_path}/systemctl\n"
                                     f"case \"$*\" in *is-active*) [ -f {tmp_path}/vis8_up ] ;; esac\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    port = closed_port()
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "NW_STATE": str(tmp_path / "s"), "NW_POWERSHELL": str(bin_ / "ps"),
           "NW_T7": "127.0.0.1", "NW_T7_WIN": "127.0.0.1", "NW_T7_WIN_PORT": str(port), "NW_T3": "127.0.0.1",
           "NW_SSH_PORT": str(port)}                                # CI runners have their own sshd on 22

    def run(now="0300"):
        assert POPEN(["bash", str(SCRIPT)], env={**env, "NW_NOW": now}).wait(120) == 0
        return tmp_path
    return run


def lines(p, name):
    f = p / name
    return f.read_text().splitlines() if f.exists() else []


def test_t7_down_three_checks_wakes_it_once(watch):
    p = watch()
    p = watch()
    assert lines(p, "woke") == []                                   # 2 checks: maybe a blip
    p = watch()
    assert lines(p, "woke") == ["woke"]
    p = watch()
    assert lines(p, "woke") == ["woke"]                             # not again within 15 min
    assert "wake-on-LAN sent" in (p / "s/log.txt").read_text()
    st = json.loads((p / "s/status.json").read_text())
    assert st["t7_windows"] == "no" and st["t7_linux"] == "no"


def test_does_nothing_by_day(watch):
    for _ in range(4):
        p = watch("1200")
    assert lines(p, "woke") == [] and not (p / "s/status.json").exists()


def test_starts_our_t8_vision_model_if_off(watch):
    p = watch("2355")
    assert any(x.startswith("--user start vision-llm") for x in lines(p, "systemctl"))
    (p / "vis8_up").touch()
    (p / "systemctl").unlink()
    p = watch("2356")
    assert not any("start vision-llm" in x for x in lines(p, "systemctl"))
