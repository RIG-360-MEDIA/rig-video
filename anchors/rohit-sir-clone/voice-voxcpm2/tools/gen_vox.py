"""VoxCPM2 Hi-Fi ("ultimate") cloning: the ref clip as prompt (+ its transcript) and as reference. argv[1] = bf16|fp32."""
import sys, os, json, torch, soundfile as sf
sys.path.insert(0, "/home/trijya-7/rohit_voice_clone/test1207")
from common import *
from voxcpm import VoxCPM
prec = sys.argv[1]
src = H / "tts/models/VoxCPM2@7936080b"; mdir = src
if prec == "fp32":   # same weights, config dtype float32, in a symlinked copy; the original model folder is untouched
    mdir = OUT / "voxcpm2_fp32_model"; mdir.mkdir(exist_ok=True)
    for f in src.iterdir():
        if f.name != "config.json" and not (mdir / f.name).exists(): os.symlink(f, mdir / f.name)
    c = json.loads((src / "config.json").read_text()); c["dtype"] = "float32"; (mdir / "config.json").write_text(json.dumps(c))
assert free_mib() > (15000 if prec == "fp32" else 9000), free_mib()
m = VoxCPM.from_pretrained(str(mdir), load_denoiser=False, local_files_only=True)
sr = int(m.tts_model.sample_rate); o = OUT / f"vox_{prec}"; o.mkdir(exist_ok=True)
for r in REFS:
    for s in SEEDS:
        w = m.generate(text=TEXT, prompt_wav_path=ref_path(r), prompt_text=ref_text(r), reference_wav_path=ref_path(r),
                       seed=s, normalize=False, denoise=False)
        sf.write(str(o / f"vox{prec}_{r}_s{s}.wav"), w, sr); print("ok", r, s, round(len(w) / sr, 2), flush=True)
print("peak MiB", torch.cuda.max_memory_allocated() // 2**20)
