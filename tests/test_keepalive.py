"""t7's keep-alive (server/keepalive.sh, owner 2026-12-22): a stopped site or tunnel is started within a minute, a site
that stops answering is restarted, and the clip checker is up before the night. systemctl and curl are fakes."""
import os
import pathlib
import subprocess

import pytest

ROOT = pathlib.Path(__file__).parent.parent
UNITS = ROOT / "hosts/t7/systemd"
POPEN = subprocess.Popen                                            # taken before conftest blocks real processes


@pytest.fixture
def run(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (tmp_path / ".config/rigvideo").mkdir(parents=True)
    (tmp_path / ".config/rigvideo/tunnel.token").write_text("x")
    # a unit is active when a file of its name exists; every start / restart is recorded
    (bin_ / "systemctl").write_text(f'#!/bin/bash\nfor u; do :; done\ncase "$*" in *is-active*) [ -e {tmp_path}/up-$u ];; '
                                    f'*) echo "$2 $u" >> {tmp_path}/calls;; esac\n')
    (bin_ / "curl").write_text(f'#!/bin/bash\n[ -e {tmp_path}/answers ] && echo \'{{"ok":true}}\'\n')
    for f in bin_.iterdir():
        f.chmod(0o755)

    def go(up=("rigvideo-api", "rigvideo-tunnel", "vo-vision"), answers=True, hour="15", times=1):
        for f in [*tmp_path.glob("up-*"), tmp_path / "answers", tmp_path / "calls"]:
            f.unlink(missing_ok=True)
        for u in up:
            (tmp_path / f"up-{u}").touch()
        if answers:
            (tmp_path / "answers").touch()
        env = {"HOME": str(tmp_path), "PATH": f"{bin_}:{os.environ['PATH']}", "KA_HOUR": hour}
        for _ in range(times):
            assert POPEN(["bash", str(ROOT / "server/keepalive.sh")], env=env, stdout=subprocess.DEVNULL).wait(30) == 0
        f = tmp_path / "calls"
        return f.read_text().splitlines() if f.exists() else []
    return go


def test_all_up_touches_nothing(run):
    assert run(times=6) == []


def test_stopped_site_and_tunnel_are_started(run):
    assert run(up=(), answers=False) == ["start rigvideo-api", "start rigvideo-tunnel"]


def test_no_tunnel_token_no_tunnel(run, tmp_path):
    (tmp_path / ".config/rigvideo/tunnel.token").unlink()
    assert run(up=("rigvideo-api",)) == []


def test_silent_site_is_restarted_only_after_five_checks(run):
    assert run(answers=False, times=4) == []
    assert run(answers=False) == ["restart rigvideo-api"]
    assert run(answers=False, times=4) == []                        # the count starts again


def test_one_answer_clears_the_count(run):
    run(answers=False, times=4)
    run()
    assert run(answers=False, times=4) == []


def test_clip_checker_started_only_in_the_hour_before_the_night(run):
    up = ("rigvideo-api", "rigvideo-tunnel")
    assert run(up=up, hour="15") == []                              # by day another team may have the GPU
    assert run(up=up, hour="03") == []                              # an anchor render pauses it on purpose
    assert run(up=up, hour="00") == ["start vo-vision"]


def test_other_teams_start_conditions_do_not_apply_to_the_site():
    d = UNITS / "rigvideo-api.service.d"
    assert "ExecCondition=" in (d / "zzz-rigvideo-always.conf").read_text().splitlines()
    assert max(["zz-tr-hold.conf", "zz-sarthak-hold.conf", *(f.name for f in d.iterdir())]) == "zzz-rigvideo-always.conf"


def test_deploy_turns_it_on():
    assert "enable --now rigvideo-keepalive.timer" in (ROOT / "deploy/deploy.sh").read_text()
