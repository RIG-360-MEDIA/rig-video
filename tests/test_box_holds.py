"""User 2026-12-12: t3 and t8 are RIG-Video's while one of our jobs works there, and go back to the other teams when
our last job there is done (t7 stays held all night). The box side is hosts/shared/gpuhold.sh (tested here with a
fake systemctl); the t7 side is store.hold() around every t3 job (store.gpu) and every footage search (t8)."""
import os
import pathlib
import shlex
import shutil
import stat
import subprocess
import time

import pytest

import store

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture
def box(tmp_path):
    if not shutil.which("flock"):
        pytest.skip("gpuhold.sh needs flock (the Linux boxes and CI have it)")
    """A box: gpuhold.sh + its units list, a fake systemctl whose unit states live in files."""
    home, bin_, st = tmp_path / "home", tmp_path / "bin", tmp_path / "units"
    for d in (home, bin_, st):
        d.mkdir()
    (home / "gpuhold.sh").write_bytes((ROOT / "hosts/shared/gpuhold.sh").read_bytes())
    (home / "gpuhold.sh").chmod(0o755)
    (home / "gpuhold.units").write_text("# other teams\nasr.service\nollama.service\n")
    (st / "asr.service").write_text("active")                       # running now; ollama.service is not
    fake = bin_ / "systemctl"
    fake.write_text(f"""#!/bin/bash
# systemctl --user is-active -q U | stop U | start U
u="${{@: -1}}"; f="{st}/$u"
case "$2" in
  is-active) [ "$(cat "$f" 2>/dev/null)" = active ] ;;
  stop) echo inactive > "$f"; echo "stop $u" >> "{st}/calls" ;;
  start) echo active > "$f"; echo "start $u" >> "{st}/calls" ;;
esac
""")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    def run(*args):                                                 # os.system: conftest blocks subprocess (no real jobs)
        cmd = " ".join(shlex.quote(x) for x in [str(home / "gpuhold.sh"), *args])
        rc = os.system(f"HOME={shlex.quote(str(home))} PATH={shlex.quote(f'{bin_}:' + os.environ['PATH'])} {cmd} >/dev/null 2>&1")
        if rc:
            raise subprocess.CalledProcessError(rc, cmd)

    def state(u):
        return (st / u).read_text().strip() if (st / u).exists() else "inactive"

    def calls():
        return (st / "calls").read_text().split("\n")[:-1] if (st / "calls").exists() else []
    return run, state, calls, home


def test_first_take_pauses_last_give_restores_only_what_it_stopped(box):
    run, state, calls, _ = box
    run("take", "jobA")
    assert state("asr.service") == "inactive" and calls() == ["stop asr.service"]   # ollama was not running: untouched
    run("take", "jobB")                                             # a second job: nothing more stops
    run("give", "jobA")
    assert state("asr.service") == "inactive"                       # jobB still works on the box
    run("give", "jobB")
    assert state("asr.service") == "active" and calls() == ["stop asr.service", "start asr.service"]


def test_a_holder_gone_for_90_min_is_swept_and_the_gpu_given_back(box):
    run, state, _, home = box
    run("take", "dead-job")
    old = time.time() - 91 * 60
    os.utime(home / ".rigvideo-hold/holders/dead-job", (old, old))
    run("sweep")
    assert state("asr.service") == "active"


def test_a_refresh_keeps_the_turn(box):
    run, state, _, home = box
    run("take", "long-job")
    old = time.time() - 80 * 60
    os.utime(home / ".rigvideo-hold/holders/long-job", (old, old))
    run("take", "long-job")                                         # store.hold refreshes every 20 min
    run("sweep")
    assert state("asr.service") == "inactive"


def test_bad_ids_are_refused(box):
    run = box[0]
    with pytest.raises(subprocess.CalledProcessError):
        run("take", "x; rm -rf /")


def test_store_hold_takes_and_always_gives(monkeypatch):
    sent = []
    monkeypatch.setenv("RIGVIDEO_BOX_HOLD", "1")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: sent.append(cmd[-1]))
    with pytest.raises(RuntimeError):
        with store.hold("t8"):
            raise RuntimeError("the search failed")
    assert sent[0].startswith("gpuhold take t7-") and sent[-1].startswith("gpuhold give t7-")
    assert sent[0].split()[-1] == sent[-1].split()[-1]               # the same holder id


def test_store_hold_is_off_without_the_setting(monkeypatch):
    monkeypatch.delenv("RIGVIDEO_BOX_HOLD", raising=False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("no ssh without RIGVIDEO_BOX_HOLD=1"))
    with store.hold("t3"):
        pass


def test_an_unreachable_box_never_fails_our_job(monkeypatch):
    monkeypatch.setenv("RIGVIDEO_BOX_HOLD", "1")

    def down(*a, **k):
        raise subprocess.TimeoutExpired("ssh", 90)
    monkeypatch.setattr(subprocess, "run", down)
    with store.hold("t3"):
        pass
