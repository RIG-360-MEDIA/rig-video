"""Night-run simulation: stand-ins for everything outside our code, in one process (tests/sim/README.md).
  :18787  the footage backend's API (social_verifier "Live Cutter"), as worker.py uses it
  :18620  the vision model (OpenAI chat, JSON answers for vo_pick.py's pick/review and cropcheck.py)
  :18780  the script writer (OpenAI chat, streamed, JSON from the article's own sentences)
Faults come from $SIM/faults.json, read on every request, so a scenario changes them while the night runs:
  {"footage": {"stall": ["text part", ...], "error": [...], "delay_s": 20, "videos": 8, "long_every": 0, "down": false},
   "vision": {"down": false, "delay_s": 0, "garbage": false},
   "writer": {"down": false, "first_token_s": 0, "tps": 200}}
Every request is logged to $SIM/fakes.log."""
import hashlib, http.server, json, os, pathlib, random, re, socketserver, sys, threading, time, uuid

SIM = pathlib.Path(os.environ.get("SIM", pathlib.Path.home() / "rigsim"))
LOG = open(SIM / "fakes.log", "a", buffering=1)


def faults(part):
    try:
        return json.loads((SIM / "faults.json").read_text()).get(part, {})
    except (OSError, ValueError):
        return {}


def log(*a):
    LOG.write(time.strftime("%H:%M:%S ") + " ".join(map(str, a)) + "\n")


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def send(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


# ------------------------------------------------------------------ footage backend

PROJ, LOCK, N = {}, threading.Lock(), {}


def vid_of(text, i):
    return "s" + hashlib.sha1(f"{text}|{i}".encode()).hexdigest()[:10]


def run_keyword(k):
    """A keyword's search: queued -> searching -> videos analysed one by one -> done (or stalls / errors by fault)."""
    f = faults("footage")
    k["status"] = "searching"
    if any(x in k["text"] for x in f.get("stall", [])):
        log("footage stall", k["text"])
        return                                                       # stays "searching" forever, nothing moves
    if any(x in k["text"] for x in f.get("error", [])):
        time.sleep(2)
        k.update(status="error", error_message="sim: search failed")
        return
    n = int(f.get("videos", 8))
    m = re.search(r"limit:(\d+)", k["text"])
    n = min(n, int(m[1])) if m else n
    delay = float(f.get("delay_s", 20))
    for i in range(n):
        time.sleep(delay / max(n, 1))
        long = f.get("long_every") and i % int(f["long_every"]) == int(f["long_every"]) - 1
        live = f.get("live_every") and i % int(f["live_every"]) == int(f["live_every"]) - 2
        vid = vid_of(k["text"], i)
        if live:                                                     # a live stream: no length known, never ends downloading
            with open(SIM / "live_ids.txt", "a") as L:
                L.write(vid + "\n")
        k["videos"].append({"id": str(uuid.uuid4()), "video_id": vid, "analyzed": True, "relevance": random.Random(vid).randint(40, 95),
                            "title": f"{k['text'].split(' after:')[0][:50]} report {i}" + (" full coverage" if long else ""),
                            "channel": f"Channel {i % 3}", "published_at": "2026-12-01T10:00:00Z",
                            "duration_seconds": None if live else 43000 if long else 36, "thumbnail_url": None, "verdict": "relevant",
                            "has_transcript": True, "moments": [{"start": 3.0, "end": 9.0}, {"start": 15.0, "end": 24.0}]})
        k["progress"] = f"{i + 1} videos"
    k["status"] = "done"


def footage(h, method):
    f = faults("footage")
    if f.get("down"):
        h.send({"detail": "sim: down"}, 503)
        return
    path = h.path.split("?")[0].removeprefix("/api")
    if path == "/health":
        return h.send({"ok": True})
    if path == "/auth/login":
        return h.send({"token": "sim"})
    m = re.fullmatch(r"/footage/projects(?:/([^/]+))?(?:/(segments)/([^/]+)/keywords|/(batches)|/(edit-plan)|/(clips)|/(stop))?", path)
    if not m:
        return h.send({"detail": "not found"}, 404)
    pid = m[1]
    with LOCK:
        if method == "POST" and not pid:
            b = h.body()
            pid = str(uuid.uuid4())
            PROJ[pid] = {"id": pid, "status": "analyzing", "title": b.get("title"), "edit_plan": None, "clips": [],
                         "segments": [{"id": str(uuid.uuid4()), "position": 1, "keywords": []}]}
            threading.Timer(1.0, lambda: PROJ[pid].update(status="ready")).start()
            return h.send({"id": pid})
        p = PROJ.get(pid)
        if not p:
            return h.send({"detail": "no project"}, 404)
        if method == "GET":
            return h.send(json.loads(json.dumps(p)))
        b = h.body()
        if m[2]:
            k = {"id": str(uuid.uuid4()), "text": b["text"], "status": "idle", "progress": "", "videos": [], "rationale": ""}
            p["segments"][0]["keywords"].append(k)
            return h.send(k)
        if m[4]:
            for k in p["segments"][0]["keywords"]:
                if k["id"] in b.get("keyword_ids", []):
                    k.update(status="queued", videos=[])
                    threading.Thread(target=run_keyword, args=(k,), daemon=True).start()
            return h.send({"ok": True})
        if m[5]:
            p["edit_plan"] = {"status": "done"}
            return h.send({"ok": True})
        if m[7]:                                                     # the worker gave up: the retry makes a new project
            p["status"] = "error"
            return h.send({"ok": True})
        if m[6]:
            for c in b.get("clips", []):
                p["clips"].append({"id": str(uuid.uuid4()), "video_id": c["video_id"], "start_seconds": c["start"], "status": "error",
                                   "error_message": "sim: clips are cut from the whole video"})
            return h.send({"ok": True})
    h.send({"detail": "?"}, 400)


# ------------------------------------------------------------------ vision model

def vision(h):
    f = faults("vision")
    b = h.body()
    if f.get("down"):
        h.send({"error": "sim: down"}, 503)
        return
    N["vision"] = N.get("vision", 0) + 1
    if not f.get("slow_every") or N["vision"] % int(f["slow_every"]) == 0:
        time.sleep(float(f.get("delay_s", 0)))
    text = " ".join(x.get("text", "") for m in b["messages"] for x in (m["content"] if isinstance(m["content"], list) else [{"text": m["content"]}])
                    if isinstance(x, dict))
    if f.get("garbage"):
        out = "not json at all"
    elif "NOW CUTTING beat" in text:
        n = max([int(x) for x in re.findall(r"\bShot (\d+) \(", text)] or [10])
        most = int((re.search(r"up to (\d+)", text) or [0, 3])[1])
        out = json.dumps({"shots": [{"n": i, "kind": "footage", "shows": "the scene", "at": 1, "sound": "", "fit": "exact"} for i in range(1, n + 1)],
                          "pick": list(range(1, min(most, n) + 1)), "why": "sim"})
    elif "checking a finished" in text:
        out = json.dumps({"bad": []})
    else:
        out = json.dumps({"ok": True, "why": "sim"})
    log("vision", len(text))
    h.send({"choices": [{"message": {"content": out}}]})


# ------------------------------------------------------------------ script writer

def sentences(article):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", article) if len(s.split()) >= 6]


def script(b):
    user = b["messages"][-1]["content"]
    art = user.split("ARTICLE", 1)[-1]
    ss = sentences(art) or ["The report gives no further detail on what happened next."]
    props = (b.get("json_schema") or {}).get("properties") or {}
    if "beats" in props:
        beats = [{"picture": "event", "shows": "the scene of the event", "search": " ".join(s.split()[:5]), "text": s} for s in ss[:7]]
        while len(beats) < 3:
            beats.append(dict(beats[-1]))
        return {"headline": ss[0][:80], "event_search": " ".join(ss[0].split()[:6]), "event_filmed": True, "supported_seconds": 60,
                "pictured_date": "", "beats": beats}
    n = props["sections"]["minItems"]
    secs = [{"kind": "anchor" if i % 2 == 0 else "vo", "text": ss[i % len(ss)], "search": " ".join(ss[i % len(ss)].split()[:5])} for i in range(n)]
    return {"headline": ss[0][:80], "facts": [{"label": l, "value": ss[0][:60]} for l in ("What", "Where", "When", "Who")],
            "sections": secs, "lt": {"kicker": "WORLD", "headline": ss[0][:40], "subline": ss[-1][:60]}, "ticker": [s[:60] for s in (ss * 5)[:5]]}


def writer(h):
    f = faults("writer")
    b = h.body()
    if f.get("down"):
        h.send({"error": "sim: down"}, 503)
        return
    time.sleep(float(f.get("first_token_s", 0)))
    out = json.dumps(script(b))
    log("writer", len(out))
    if not b.get("stream"):
        return h.send({"choices": [{"message": {"content": out}}]})
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream")
    h.send_header("Connection", "close")
    h.end_headers()
    tps = float(f.get("tps", 400))
    for i in range(0, len(out), 8):
        piece = {"choices": [{"delta": {"content": out[i:i + 8]}}]}
        h.wfile.write(b"data: " + json.dumps(piece).encode() + b"\n\n")
        h.wfile.flush()
        time.sleep(1 / tps)
    h.wfile.write(b"data: [DONE]\n\n")
    h.close_connection = True


def handler(kind):
    class K(H):
        def do_GET(self):
            footage(self, "GET") if kind == "footage" else self.send({"data": [{"id": "sim"}]})

        def do_POST(self):
            {"footage": lambda: footage(self, "POST"), "vision": lambda: vision(self), "writer": lambda: writer(self)}[kind]()
    return K


class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    for port, kind in ((18787, "footage"), (18620, "vision"), (18780, "writer")):
        threading.Thread(target=S(("127.0.0.1", port), handler(kind)).serve_forever, daemon=True).start()
    log("fakes up", os.getpid())
    print("fakes up", flush=True)
    while True:
        time.sleep(3600)
