"""The chosen voice (VoxCPM2 fp32, Hi-Fi, ref r1 + its transcript, seed 23) reading the long-form passage:
Nuremberg 0:34.30-1:34.95, the same words his real voice drove in the long-form baseline. One call, whole passage."""
import sys, json, re, soundfile as sf
sys.path.insert(0, "/home/trijya-7/rohit_voice_clone/test1207")
from common import *
from voxcpm import VoxCPM
T0, T1 = 34.30, 94.95
ws = [w.strip() for a, b, w in json.load(open(D / "nuremberg_words.json")) if T0 <= (a + b) / 2 < T1]
text = re.sub(r"\b22\b", "Twenty-two", " ".join(ws))
text = text[0].upper() + text[1:]
(OUT / "long_text.txt").write_text(text + "\n"); print(text, flush=True)
assert free_mib() > 15000, free_mib()
m = VoxCPM.from_pretrained(str(OUT / "voxcpm2_fp32_model"), load_denoiser=False, local_files_only=True)
sr = int(m.tts_model.sample_rate)
w = m.generate(text=text, prompt_wav_path=ref_path("r1"), prompt_text=ref_text("r1"), reference_wav_path=ref_path("r1"),
               seed=23, normalize=False, denoise=False)
sf.write(str(OUT / "vox_long_fp32_r1_s23.wav"), w, sr); print("ok", round(len(w) / sr, 2), flush=True)
