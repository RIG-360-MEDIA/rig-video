"""2026-12-04 long-form test: the D1 recipe (baseline) over 60 s of his REAL voice, Nuremberg 0:34.30-1:34.95.
5 chained scenes of 328 frames in ONE Context-Loop job: scene 1 = D1 exactly (seed 42), scenes 2-5 continue it with the main
pipeline's soft_av join (39-frame picture prefix, video_blend 39) and the vetted chain seeds. His audio is locked (never
regenerated) and each scene's lips follow its slice of it. References (studio, face, 6 s speaking clip) stay on every scene.
usage: long1204.py [--dry] [--pause]"""
import json, filecmp, sys, time, datetime, pathlib, shutil, subprocess, re
sys.path.insert(0, "/home/trijya-7/anchor-studio/studio-app")
from pipeline.orchestrator import comfy, gpu
from pipeline.build_main import seeds

def _kill_ours(log=print):          # only our :8199 ComfyUI (2026-12-01 lesson: never rig-grow's :8188/:8189)
    subprocess.run(["pkill", "-9", "-f", "[m]ain.py --listen 0.0.0.0 --port 8199"]); log("ComfyUI killed (ours, :8199 only)")
comfy.kill = _kill_ours
gpu.LEAVE_ALONE = (*gpu.LEAVE_ALONE, "rig-grow")

H = pathlib.Path.home()
K = H / "anchor-studio/rohit_voice_1128/KEEP_d1_2026-12-04"       # the baseline, read-only
O = H / "anchor-studio/rohit_voice_1128/long_1204"; O.mkdir(exist_ok=True)
CIN = H / "anchor-studio/repos/ComfyUI-v038/input"
RUN, WAV = "wide_rohit1204_long60", "rohit_real_long60.wav"
T0, T1 = 34.30, 94.95
LOUD = "loudnorm=I=-17:TP=-1.5:LRA=20:linear=true"                  # the exact filter D1's audio went through (D1: -17.8 LUFS, -1.5 dBFS)
SHOT, CTX, N = 328, 39, 5                                           # 328 + 4 x 289 = 1484 frames = 61.83 s

# ---- his audio: D1's loudnorm, 24 kHz mono like D1, padded with silence to the chain length ----
src = H / "rohit_voice_clone/raw/nuremberg.wav"
total = (SHOT + (N - 1) * (SHOT - CTX)) / 24
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(T0), "-to", str(T1), "-i", str(src), "-af",
                f"{LOUD},aresample=24000,apad=whole_dur={total + 0.2:.3f}", "-ac", "1", "-c:a", "pcm_s16le", str(O / WAV)], check=True)
peak = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(O / WAV), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
print(f"audio: {LOUD}, {re.findall(r'max_volume: (-?[\d.]+) dB', peak)[0]} dBFS peak, chain {total:.2f} s, speech {T1 - T0:.2f} s")

# ---- words per scene, by midpoint, in each scene's NEW frames (the 39-frame prefix repeats the previous scene's tail) ----
words = [(a - T0, b - T0, w.strip()) for a, b, w in json.load(open(H / "rohit_voice_clone/nuremberg_words.json")) if T0 <= (a + b) / 2 < T1]
starts = [0] + [(SHOT + k * (SHOT - CTX)) / 24 for k in range(N - 1)] + [1e9]
lines = [" ".join(w for a, b, w in words if starts[i] <= (a + b) / 2 < starts[i + 1]) for i in range(N)]
lines = [re.sub(r"\b22\b", "Twenty-two", l) for l in lines]
lines = [l if i and not re.search(r"[.!?]$", lines[i - 1]) else l[0].upper() + l[1:] for i, l in enumerate(lines)]

# ---- prompts: D1's prompt with generic acting beats; scenes 2-5 say they continue without a seam ----
d1 = (K / "wide_rohit1130_d1_job.json").read_text(); p = json.loads(d1); p = p.get("prompt", p)
base = json.loads(p["1700"]["inputs"]["plan_json"])["shots"][0]["prompt"]
pre, rest = base.split("His chin lifts slightly and his brows rise a touch as <Subject 1> (S1) says in a measured, serious voice, ")
post = rest[rest.index("His forehead stays smooth;"):]
BEATS = ("His head gives small nods on the stressed words, his brows lift a touch on the key words and draw together briefly at the "
         "gravest moments, and at each full stop his face settles for a moment and he takes a small visible breath. ")
CONT = ("[Shot 1] continues the same live broadcast from the incoming video prefix without a seam: the same anchor, framing, "
        "studio, lighting, colour and exposure carry on unchanged, with zero drift. ")
END = "After his last word he stops speaking, closes his mouth and holds still, calm and steady, looking at the camera. "
def prompt(i):
    s = pre if i == 0 else pre.replace("[Shot 1] A medium static shot", CONT + "A medium static shot", 1)
    s += ("His chin lifts slightly and his brows rise a touch as <Subject 1> (S1) says in a measured, serious voice, " if i == 0 else
          "<Subject 1> (S1) continues the read in the same measured, serious voice, saying, ")
    s += f"<d>[English]{lines[i]}</d> " + BEATS + (END if i == N - 1 else "") + post
    assert s.count("<d>") == 1
    return s

shot_seed, chain = seeds(0, N - 1)
plan = json.loads(p["1700"]["inputs"]["plan_json"])
plan["shots"] = [{"id": f"long_{i + 1}", "prompt": prompt(i), "length": SHOT, "steps": 8, "seed": shot_seed if i == 0 else chain[i - 1]}
                 for i in range(N)]
p["1700"]["inputs"].update(plan_json=json.dumps(plan, indent=2), run_name=RUN, video_blend_frames=CTX)
p["1706"]["inputs"]["filename"] = RUN
p["1951a"]["inputs"]["audio"] = WAV
p["1954"]["inputs"].update(incoming_transition="soft_av")          # the main pipeline's join; lock_source_audio stays on
assert p["1954"]["inputs"]["lock_source_audio"] and p["1954"]["inputs"]["final_audio"] == "source"
job = O / f"{RUN}_job.json"; job.write_text(json.dumps({"prompt": p}, indent=1))
for f in ("studio_wide_r2.png", "face_r3.png", "rohit_speaking6_r4.mp4"):   # already in input/ from D1 (read-only); check, don't copy
    assert filecmp.cmp(K / f, CIN / f, shallow=False), f
shutil.copy2(O / WAV, CIN / WAV)
for i, sh in enumerate(plan["shots"]):
    print(f"scene {i + 1} seed {sh['seed']} new from {starts[i]:.2f} s: {lines[i]}")
if "--dry" in sys.argv:
    print("\n--- scene 2 prompt ---\n" + plan["shots"][1]["prompt"]); sys.exit()

rec = O / "gpu_record.json"
try:
    if "--pause" in sys.argv:   # backup restore timer 180 min (5 scenes ~ 55-60 min)
        gpu.pause(rec, (datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=180)).strftime("%Y-%m-%d %H:%M:%S UTC"))
    mon = subprocess.Popen(["nvidia-smi", "--query-gpu=timestamp,memory.used,utilization.gpu,temperature.gpu,power.draw",
                            "--format=csv,noheader", "-l", "15"], stdout=open(O / f"{RUN}_gpu.csv", "w"))
    try:
        comfy.start()
        pid = comfy.submit(job); print("submitted", RUN, pid, time.strftime("%H:%M:%S"), flush=True)
        ok, secs, err = comfy.wait(pid, time.time() + 170 * 60)
        print("RESULT", RUN, ok, round(secs), err, flush=True)
        if ok:
            shutil.copy2(comfy.newest(f"h3_chains/{RUN}/final/*.mp4"), O / f"{RUN}.mp4")
    finally:
        comfy.kill(); mon.terminate()
finally:
    if "--pause" in sys.argv:
        gpu.restore(rec)
    print("finished", flush=True)
