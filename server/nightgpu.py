"""t7's GPU belongs to RIG-Video alone in the night window (user 2026-12-09: "as soon as our window arrives, the GPU
should solely belong to us"). After 0-video nights where other teams' models shared the GPU (12-05, 12-09).

claim(), every 30 s inside the window (app.monitor):
  - stops the other teams' GPU services and timers on t7 (PAUSE), once, and records them;
  - then stops ANY other process that opens the GPU (/dev/dxg on WSL; nvidia-smi cannot list processes there), whoever
    started it: its user unit is stopped and recorded, a bare process is SIGTERM'd (SIGKILL if seen again) and recorded.
    Ours: anything in rigvideo-api.service (workers, footage backend, ComfyUI, foley) or vo-vision.service.
release(), outside the window (after app.stop_by_day at 07:00): everything recorded comes back (gpu.py restore). An
independent systemd timer at 07:05 IST restores too, in case the API is down then.
The record is DATA/night_gpu/paused.json: Pranav-Tools' gpu guard keeps its worker off while an anchor-studio pause
record is open, so it does not fight this.
"""
import datetime as dt
import json
import os
import pathlib
import signal
import subprocess
import time

import store

OURS = ("rigvideo-api.service", "vo-vision.service")
PAUSE = ["collect-ollama.service", "ollama-robin.service", "mesh-llm.service", "pt-worker-box-gpu.service",
         "ask-reranker.service", "collect-vision-llm.service", "collect-video-worker.timer"]
SEEN = {}                                                           # pid -> times found on the GPU after a SIGTERM


OUR_CODE = ("/anchor-studio/", "/vo_check/")                       # our code and models live here


def ours(cmd):
    """A process of ours started outside the API (by hand over ssh, 2026-12-10: the guard stopped our own footage
    backend and a clip check): ours by what it runs, not only by the unit it runs in."""
    return any(p in cmd for p in OUR_CODE)


def on():
    return os.environ.get("RIGVIDEO_NIGHT_GPU", "1") == "1"


def record():
    return store.DATA / "night_gpu" / "paused.json"


def sh(*cmd):
    return subprocess.run(list(cmd), capture_output=True, text=True)


def active(unit):
    return sh("systemctl", "--user", "is-active", "--quiet", unit).returncode == 0


def gpu_procs():
    """[(pid, unit, cmdline)] of every process with the GPU device open or mapped."""
    out = []
    for d in pathlib.Path("/proc").glob("[0-9]*"):
        try:
            if not (any("dxg" in os.readlink(f) for f in (d / "fd").iterdir()) or "dxg" in (d / "maps").read_text()):
                continue
            cg = (d / "cgroup").read_text()
            unit = next((x for x in reversed(cg.replace("/", "\n").split()) if x.endswith((".service", ".scope"))), "")
            out.append((int(d.name), unit, (d / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()))
        except (OSError, ValueError):
            continue
    return out


def load():
    rf = record()
    try:
        return json.loads(rf.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def save(rec):
    record().parent.mkdir(parents=True, exist_ok=True)
    record().write_text(json.dumps(rec, indent=1))


def schedule_restore(log):
    """The independent restore at 07:05 IST (the window's end + 5 min), whatever happens to the API."""
    end = dt.time.fromisoformat(store.window().split("-")[1])
    t = dt.datetime.combine(store.now().date(), end, store.IST) + dt.timedelta(minutes=5)
    if t <= store.now():
        t += dt.timedelta(days=1)
    cal = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    from app import TOOLS_PY, APPDIR                                # the same restore the render pause uses
    r = sh("systemd-run", "--user", f"--unit=rigvideo-night-restore-{int(time.time())}", f"--on-calendar={cal}",
           "--timer-property=AccuracySec=1s", TOOLS_PY, str(APPDIR / "pipeline/orchestrator/gpu.py"), "restore", str(record()))
    log(f"night GPU: restore scheduled {cal}" + ("" if r.returncode == 0 else f" FAILED: {r.stderr.strip()[:200]}"))


def stop_unit(rec, unit, log, why):
    r = sh("systemctl", "--user", "stop", unit)
    if unit not in rec["services"]:
        rec["services"].append(unit)
    save(rec)
    log(f"night GPU: stopped {unit} ({why})" + ("" if r.returncode == 0 else f" FAILED: {r.stderr.strip()[:200]}"))


def claim(log=print):
    if not on():
        return
    rec = load()
    if rec is None:
        rec = {"services": [], "procs": [], "at": store.stamp()}
        save(rec)                                                   # written before anything stops: restore always has it
        schedule_restore(log)
        for u in PAUSE:
            if active(u):
                stop_unit(rec, u, log, "the night window is RIG-Video's")
    for pid, unit, cmd in gpu_procs():
        if unit in OURS or pid == os.getpid() or ours(cmd):
            continue
        if unit.endswith(".service") and active(unit):              # a user unit: stop it (it stays stopped; restored at 07:00)
            stop_unit(rec, unit, log, f"it opened the GPU: {cmd[:80]}")
            continue
        n = SEEN[pid] = SEEN.get(pid, 0) + 1
        if n == 1 and not any(p["cmdline"] == cmd.split() for p in rec["procs"]):
            try:
                rec["procs"].append({"pid": pid, "cmdline": cmd.split(), "cwd": os.readlink(f"/proc/{pid}/cwd"),
                                     "env": dict(kv.split("=", 1) for kv in pathlib.Path(f"/proc/{pid}/environ").read_bytes()
                                                 .decode(errors="replace").split("\0") if "=" in kv)})
                save(rec)
            except OSError:
                pass
        try:
            os.kill(pid, signal.SIGTERM if n == 1 else signal.SIGKILL)
            log(f"night GPU: {'SIGTERM' if n == 1 else 'SIGKILL'} pid {pid} ({unit or 'no unit'}): {cmd[:100]}")
        except OSError:
            pass


def release(log=print):
    """Outside the window: bring back what claim() stopped (idempotent: the record is renamed once restored)."""
    if not record().exists():
        return
    from app import TOOLS_PY, APPDIR
    r = sh(TOOLS_PY, str(APPDIR / "pipeline/orchestrator/gpu.py"), "restore", str(record()))
    SEEN.clear()
    log("night GPU: other teams' GPU services restored" + ("" if r.returncode == 0 else f" FAILED: {r.stderr.strip()[:200]}"))
