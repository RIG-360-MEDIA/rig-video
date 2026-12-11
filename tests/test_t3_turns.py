"""2026-12-10: voices waited ~30 min on t3 behind a stream of scripts (scripts share t3, a voice needs it alone). A
waiting voice now goes before scripts that come after it; scripts already running finish first."""
import threading
import time

import store


def test_a_waiting_voice_goes_before_later_scripts(monkeypatch):
    monkeypatch.setattr("subprocess.run", lambda *a, **k: None)     # no t3: only the turn order is tested
    order, first_in = [], threading.Event()

    def take(use, name, hold, started=None):
        with store.gpu(use):
            order.append(f"{name} in")
            if started:
                started.set()
            time.sleep(hold)
            order.append(f"{name} out")                             # still holding t3

    a = threading.Thread(target=take, args=("writer", "script A", 0.6, first_in))
    a.start()
    first_in.wait(2)
    v = threading.Thread(target=take, args=("voice", "voice", 0.1))
    v.start()
    time.sleep(0.15)                                                # the voice is waiting for script A
    b = threading.Thread(target=take, args=("writer", "script B", 0.1))
    b.start()
    for t in (a, v, b):
        t.join(5)
    assert order.index("voice in") > order.index("script A out")    # running script finishes first
    assert order.index("voice in") < order.index("script B in")     # the later script waits for the voice


def test_scripts_still_share(monkeypatch):
    monkeypatch.setattr("subprocess.run", lambda *a, **k: None)
    inside, peak, lock = [0], [0], threading.Lock()

    def script():
        with store.gpu("writer"):
            with lock:
                inside[0] += 1
                peak[0] = max(peak[0], inside[0])
            time.sleep(0.2)
            with lock:
                inside[0] -= 1
    ts = [threading.Thread(target=script) for _ in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(5)
    assert peak[0] == 3
