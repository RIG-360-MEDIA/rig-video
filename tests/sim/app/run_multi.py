"""Fake run_multi.py (the GPU render): each appearance's video = a still the length of its master, with that audio.
$SIM/faults.json "render": {"hang": true} never ends (no CPU, no output: a real hang), {"fail": true} exits 1,
{"secs": N} each appearance takes N s, working all along (~1 CPU s in 10, as sampling on the GPU does)."""
import json, os, pathlib, subprocess, sys, time
f = json.load(open(os.environ["SIM"] + "/faults.json")).get("render", {})
if f.get("hang"):
    while True:
        time.sleep(3600)
if f.get("fail"):
    sys.exit("sim: render failed")
base = pathlib.Path(sys.argv[1])
for a in sys.argv[2:]:
    d = base / a.split(":")[0]
    name = (d / "run.txt").read_text().strip()
    wav = d / "master_seed.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x334455:s=1280x736:r=24", "-i", str(wav), "-shortest",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(d / f"{name}.mp4")], check=True)
    print("rendered", a, flush=True)
    end = time.time() + float(f.get("secs", 20))
    while time.time() < end:                    # slow but alive: a little CPU every 10 s
        t = time.time()
        while time.time() - t < 1:
            pass
        time.sleep(9)
