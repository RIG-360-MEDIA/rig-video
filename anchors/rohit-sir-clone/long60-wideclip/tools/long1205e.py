"""wideclip (2026-12-05, user idea): the same 6 s of him speaking (Nuremberg 14:27.5-14:33.5), but the ORIGINAL WIDE framing
(same studio, same framing as D1) instead of the chest-up crop that pulled shots 2+ into a close-up. Studio + face pictures +
wide clip (with its audio) on every shot. Scaled to 768x432 so the reference stays near D1's token count (H3 resizes a 1080p
reference video to ~1344x768 = ~26k extra tokens, an OOM risk on 24 GB). Prompts = refsall's (real wide framing). Resumes at
scene 2 from the same D1 scene-1 checkpoint. usage: long1205e.py [--dry] [--pause]"""
import json, sys, time, datetime, pathlib, shutil, subprocess
sys.path.insert(0, "/home/trijya-7/anchor-studio/studio-app")
from pipeline.orchestrator import comfy, gpu

def _kill_ours(log=print):
    subprocess.run(["pkill", "-9", "-f", "[m]ain.py --listen 0.0.0.0 --port 8199"]); log("ComfyUI killed (ours, :8199 only)")
comfy.kill = _kill_ours
gpu.LEAVE_ALONE = (*gpu.LEAVE_ALONE, "rig-grow")

H = pathlib.Path.home()
O = H / "anchor-studio/rohit_voice_1128/long_1205"
CH = H / "anchor-studio/repos/ComfyUI-v038/output/h3_chains"
CIN = H / "anchor-studio/repos/ComfyUI-v038/input"
RUN, OUT, CLIP = "wide_rohit1204_long60", "wide_rohit1205_long60_wideclip", "rohit_wide6_768.mp4"

src = H / "nuremberg-vertical/Nuremberg For Graphics.mp4"
if not (CIN / CLIP).exists():   # same window and frame count as rohit_speaking6_r4.mp4 (145 frames at 24 fps), uncropped
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "867.5", "-i", str(src), "-t", "6.0417", "-vf", "fps=24,scale=768:432:flags=lanczos",
                    "-frames:v", "145", "-c:v", "libx264", "-crf", "12", "-c:a", "aac", "-b:a", "256k", "-ac", "2", str(O / CLIP)], check=True)
    shutil.copy2(O / CLIP, CIN / CLIP)

p = json.loads((O / "wide_rohit1205_long60_refs1_job.json").read_text())["prompt"]        # scheduled-ref graph, start_clip 2
plan = json.loads(json.loads((O / "wide_rohit1205_long60_refsall_job.json").read_text())["prompt"]["1700"]["inputs"]["plan_json"])
for sh in plan["shots"][1:]:
    assert "<Video 1>" in sh["prompt"] and "medium" not in sh["prompt"]
p["1700"]["inputs"]["plan_json"] = json.dumps(plan, indent=2)
p["1706"]["inputs"]["filename"] = OUT
p["9821"] = {"class_type": "LoadVideo", "inputs": {"file": CLIP}}
p["9822"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["9821", 0]}}
p["9901"]["inputs"]["scenes"] = ""; p["9902"]["inputs"]["scenes"] = ""                 # both pictures on every scene
p["9903"]["inputs"].update(video=["9822", 0], audio=["9822", 1], scenes="")              # the wide clip on every scene
assert p["1701"]["inputs"]["start_clip"] == 2                                            # scene 1 = the D1 checkpoint
job = O / f"{OUT}_job.json"; job.write_text(json.dumps({"prompt": p}, indent=1)); print("job ok", job)
if "--dry" in sys.argv:
    sys.exit()

bk = CH / f"{RUN}__backup_1205_before_wideclip"
if not bk.exists():
    shutil.copytree(CH / RUN, bk); print("backed up", bk, flush=True)
rec = O / "gpu_record_wideclip.json"
try:
    if "--pause" in sys.argv:
        gpu.pause(rec, (datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=170)).strftime("%Y-%m-%d %H:%M:%S UTC"))
    mon = subprocess.Popen(["nvidia-smi", "--query-gpu=timestamp,memory.used,utilization.gpu,temperature.gpu,power.draw",
                            "--format=csv,noheader", "-l", "15"], stdout=open(O / f"{OUT}_gpu.csv", "w"))
    try:
        comfy.start()
        pid = comfy.submit(job); print("submitted", OUT, pid, time.strftime("%H:%M:%S"), flush=True)
        ok, secs, err = comfy.wait(pid, time.time() + 150 * 60)
        print("RESULT", OUT, ok, round(secs), err, flush=True)
        if ok:
            shutil.copy2(comfy.newest(f"h3_chains/{RUN}/final/*.mp4"), O / f"{OUT}.mp4")
    finally:
        comfy.kill(); mon.terminate()
finally:
    if "--pause" in sys.argv:
        gpu.restore(rec)
    print("finished", flush=True)
