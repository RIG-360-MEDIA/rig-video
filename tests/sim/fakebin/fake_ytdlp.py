"""Fake yt-dlp: writes a synthetic video for the asked id (from $SIM/media), or misbehaves per $SIM/faults.json "ytdlp":
  {"hang_ids": [...], "hang_every": 0, "fail_every": 0, "slow_s": 0, "block_every": 0}
hang = sleeps for ever (a stuck download); block = "HTTP Error 429" / "not a bot" on stderr, exit 1."""
import hashlib, json, os, pathlib, shutil, sys, time
SIM = pathlib.Path(os.environ["SIM"])
a = sys.argv[1:]
out = pathlib.Path(a[a.index("-o") + 1])
url = a[-1]
vid = url.rsplit("=", 1)[-1]
try:
    f = json.loads((SIM / "faults.json").read_text()).get("ytdlp", {})
except (OSError, ValueError):
    f = {}
h = int(hashlib.sha1(vid.encode()).hexdigest(), 16)
with open(SIM / "ytdlp.log", "a") as L:
    L.write(f"{time.strftime('%H:%M:%S')} {os.getpid()} {vid} {out.name}\n")
live = (SIM / "live_ids.txt").read_text().split() if (SIM / "live_ids.txt").exists() else []
mf = a[a.index("--match-filter") + 1] if "--match-filter" in a else ""
if vid in live and "!is_live" in mf:                         # yt-dlp's own filter: a live stream is skipped, no file
    print(f"[youtube] {vid}: does not pass filter ({mf}), skipping ..")
    sys.exit(0)
if vid in live or vid in f.get("hang_ids", []) or f.get("hang_every") and h % int(f["hang_every"]) == 0:
    while True:
        time.sleep(3600)
if f.get("block_every") and h % int(f["block_every"]) == 1:
    sys.stderr.write("ERROR: [youtube] " + vid + ": HTTP Error 429: Too Many Requests\n")
    sys.exit(1)
if f.get("fail_every") and h % int(f["fail_every"]) == 2:
    sys.stderr.write("ERROR: [youtube] " + vid + ": Video unavailable\n")
    sys.exit(1)
base = sorted((SIM / "media").glob("base*.mp4"))
out.parent.mkdir(parents=True, exist_ok=True)
slow = float(f.get("slow_s", 0)) if not f.get("slow_every") or h % int(f["slow_every"]) == 0 else 0
if slow:                                                     # a slow link: the file arrives a little every 5 s, as yt-dlp's .part
    part, data = pathlib.Path(str(out) + ".part"), base[h % len(base)].read_bytes()
    n = max(1, int(slow / 5))
    with open(part, "wb") as w:
        for i in range(n):
            w.write(data[i * len(data) // n:(i + 1) * len(data) // n] + os.urandom(200_000))
            w.flush()
            os.fsync(w.fileno())
            time.sleep(5)
    part.unlink()
shutil.copy(base[h % len(base)], out)
if "--write-info-json" in a:
    info = json.dumps({"id": vid, "upload_date": "20261201", "duration": 36})
    out.with_suffix(".info.json").write_text(info)
    pathlib.Path(str(out) + ".info.json").write_text(info)
