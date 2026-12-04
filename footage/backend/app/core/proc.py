import subprocess


def run_checked(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run(..., check=True) raises CalledProcessError whose
    default str() is just "Command [...] returned non-zero exit status N" --
    it captures stdout/stderr but doesn't include them in the message, so
    every failure this app has hit in production has shown up as a
    genuinely unhelpful, cause-free error with no way to diagnose it short
    of reproducing it locally. This re-raises with the actual stderr
    included."""
    kwargs.setdefault("capture_output", True)
    kwargs.setdefault("text", True)
    try:
        return subprocess.run(cmd, check=True, **kwargs)
    except subprocess.CalledProcessError as e:
        stderr = (e.stderr or "").strip()
        raise RuntimeError(
            f"Command failed (exit {e.returncode}): {' '.join(cmd)}\n{stderr}"
        ) from e


def run_group(cmd: list[str], timeout: float | None = None, **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run(cmd, capture_output=True, text=True, timeout=...) for yt-dlp, in its own process group. On a timeout
    subprocess.run kills only its child -- settings.ytdlp_bin is a wrapper script, so the real yt-dlp lives on holding the
    output pipe and subprocess.run waits on it forever (RIG-Video night of 2026-12-03). Here the whole group goes."""
    import os
    import signal
    kwargs.pop("capture_output", None)                 # always captured
    kwargs.setdefault("text", True)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                         start_new_session=True, **kwargs)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        raise
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)          # nothing it started outlives it
        except (ProcessLookupError, PermissionError):
            pass
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)
