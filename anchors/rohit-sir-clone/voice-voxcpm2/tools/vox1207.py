"""H3 tests of the chosen voice (VoxCPM2 fp32 r1 s23), 2026-12-07. Everything except the audio is the saved baseline:
  d1   = the D1 job (KEEP_d1) with his real voice swapped for the chosen voice (same words, seed 42, same prompt/refs)
  long = the long-form baseline (KEEP_long60_wideclip) procedure: step A = the classic graph, scene 1 only (scene_range "1",
         chest-up clip); step B = the scheduled wide-clip graph resuming at scene 2. 4 scenes, because the voice reads the
         passage in 47 s (his real read: 60.6 s); seeds 42/52000/52103/54206, the baseline's shot-1 / shot-2 / last-shot prompt
         templates with only the <d> lines changed (words split per scene by the take's own word timings).
usage: vox1207.py build | vox1207.py run d1|long [--pause]"""
import json, re, sys, time, datetime, pathlib, shutil, subprocess, filecmp
H = pathlib.Path.home()
R = H / "anchor-studio/rohit_voice_1128"; T = H / "rohit_voice_clone/test1207"; O = R / "vox_1207"; O.mkdir(exist_ok=True)
CIN = H / "anchor-studio/repos/ComfyUI-v038/input"
KD1, KL = R / "KEEP_d1_2026-12-04", R / "KEEP_long60_wideclip_2026-12-05"
RUN_D1, RUN_L = "wide_rohit1207_vox_d1", "wide_rohit1207_vox_long"
SHOT, CTX = 328, 39
load = lambda f: (lambda j: j.get("prompt", j))(json.loads(pathlib.Path(f).read_text()))
put = lambda t, line: re.sub(r"<d>\[English\].*?</d>", lambda m: f"<d>[English]{line}</d>", t, count=1, flags=re.S)

def build():
    for f in ("rohit_vox_d1.wav", "rohit_vox_long.wav"): shutil.copy2(T / f, CIN / f)
    for f in ("studio_wide_r2.png", "face_r3.png", "rohit_speaking6_r4.mp4", "rohit_wide6_768.mp4"):
        assert filecmp.cmp(KL / "inputs" / f, CIN / f, shallow=False), f
    p = load(KD1 / "wide_rohit1130_d1_job.json")                                   # ---- 13 s: D1 with the voice swapped
    p["1951a"]["inputs"]["audio"] = "rohit_vox_d1.wav"
    p["1700"]["inputs"]["run_name"] = RUN_D1; p["1706"]["inputs"]["filename"] = RUN_D1
    (O / f"{RUN_D1}_job.json").write_text(json.dumps({"prompt": p}, indent=1))
    W = json.loads((T / "vox_long_words.json").read_text()); n = W["shots"]         # ---- long form
    starts = [0] + [(SHOT + k * (SHOT - CTX)) / 24 for k in range(n - 1)] + [1e9]
    lines = [" ".join(w for a, b, w in W["words"] if starts[i] <= (a + b) / 2 < starts[i + 1]) for i in range(n)]
    lines = [l if i and not re.search(r"[.!?]$", lines[i - 1]) else l[0].upper() + l[1:] for i, l in enumerate(lines)]
    assert all(lines) and " ".join(lines).split() == [w for _, _, w in W["words"]]
    B = load(KL / "jobs/wide_rohit1205_long60_wideclip_job.json"); A = load(KL / "jobs/wide_rohit1204_long60_job.json")
    tpl = json.loads(B["1700"]["inputs"]["plan_json"])["shots"]
    shots = [put(tpl[0]["prompt"], lines[0])] + [put(tpl[1]["prompt"], l) for l in lines[1:-1]] + [put(tpl[4]["prompt"], lines[-1])]
    seeds = [42, 52000, 52103, 54206, 52103][:n]
    for job, rng, name in ((A, "1", "A"), (B, "", "B")):
        plan = json.loads(job["1700"]["inputs"]["plan_json"])
        plan["shots"] = [{"id": f"long_{i + 1}", "prompt": s, "length": SHOT, "steps": 8, "seed": seeds[i]} for i, s in enumerate(shots)]
        job["1700"]["inputs"].update(plan_json=json.dumps(plan, indent=2), run_name=RUN_L)
        job["1951a"]["inputs"]["audio"] = "rohit_vox_long.wav"; job["1706"]["inputs"]["filename"] = RUN_L
        for k in ("1701", "1930"): job[k]["inputs"]["scene_range"] = rng
        assert job["1701"]["inputs"]["start_clip"] == (1 if name == "A" else 2)
        assert all(s.count("<d>") == 1 for s in shots) and "medium" not in "".join(shots[1:])
        (O / f"{RUN_L}_{name}_job.json").write_text(json.dumps({"prompt": job}, indent=1))
    for i, l in enumerate(lines): print(f"scene {i + 1} seed {seeds[i]} from {starts[i]:.2f} s: {l}")

def run(mode, pause):
    sys.path.insert(0, str(H / "anchor-studio/studio-app"))
    from pipeline.orchestrator import comfy, gpu
    def _kill_ours(log=print):      # only our :8199 ComfyUI, never rig-grow's
        subprocess.run(["pkill", "-9", "-f", "[m]ain.py --listen 0.0.0.0 --port 8199"]); log("ComfyUI killed (ours, :8199 only)")
    comfy.kill = _kill_ours; gpu.LEAVE_ALONE = (*gpu.LEAVE_ALONE, "rig-grow")
    jobs = [(RUN_D1, O / f"{RUN_D1}_job.json")] if mode == "d1" else [(RUN_L, O / f"{RUN_L}_A_job.json"), (RUN_L, O / f"{RUN_L}_B_job.json")]
    rec = O / f"gpu_record_{mode}.json"
    try:
        if pause:
            gpu.pause(rec, (datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=120)).strftime("%Y-%m-%d %H:%M:%S UTC"))
        mon = subprocess.Popen(["nvidia-smi", "--query-gpu=timestamp,memory.used,utilization.gpu,temperature.gpu,power.draw",
                                "--format=csv,noheader", "-l", "15"], stdout=open(O / f"{mode}_gpu.csv", "w"))
        try:
            comfy.start()
            for run_name, job in jobs:
                pid = comfy.submit(job); print("submitted", job.name, pid, time.strftime("%H:%M:%S"), flush=True)
                ok, secs, err = comfy.wait(pid, time.time() + 90 * 60)
                print("RESULT", job.name, ok, round(secs), err, flush=True)
                if not ok: break
            if ok:
                out = O / f"{jobs[-1][0]}.mp4"; shutil.copy2(comfy.newest(f"h3_chains/{jobs[-1][0]}/final/*.mp4"), out); print("saved", out)
        finally:
            comfy.kill(); mon.terminate()
    finally:
        if pause: gpu.restore(rec)
        print("finished", flush=True)

if __name__ == "__main__":
    build() if sys.argv[1] == "build" else run(sys.argv[2], "--pause" in sys.argv)
