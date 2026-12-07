"""Audio for the H3 tests, in the chosen voice. Same treatment as his real-voice files: lead silence cut so speech starts at
0.15 s (as in D1's real window), D1's loudnorm, 24 kHz mono, padded. Also word timings for the long take (script words, so
the <d> lines keep the script's spelling), for splitting the long take into shots. Run with voice-analysis-venv."""
import sys, json, re, difflib, subprocess, numpy as np, soundfile as sf
sys.path.insert(0, "/home/trijya-7/rohit_voice_clone")
from vmatch import words
T = "/home/trijya-7/rohit_voice_clone/test1207/"
LOUD = "loudnorm=I=-17:TP=-1.5:LRA=20:linear=true"
SHOT, CTX = 328, 39

def onset(f):
    x, sr = sf.read(f); h = int(sr * 0.01)
    e = np.array([20 * np.log10(np.sqrt(np.mean(x[i:i + h] ** 2)) + 1e-9) for i in range(0, len(x) - h, h)])
    return np.where(e > e.max() - 40)[0][0] * 0.01

def make(src, dst, total, trim_to=None):
    cut = max(0.0, onset(src) - 0.15)
    tail = f",atrim=0:{trim_to}" if trim_to else ""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{cut:.3f}", "-i", src, "-af",
                    f"{LOUD},aresample=24000,apad=whole_dur={total:.3f}{tail}", "-ac", "1", "-c:a", "pcm_s16le", dst], check=True)
    return cut

c1 = make(T + "vox_fp32/voxfp32_r1_s23.wav", T + "rohit_vox_d1.wav", 13.67, 13.67)      # D1's real file is exactly 13.67 s
n = 4; total = (SHOT + (n - 1) * (SHOT - CTX)) / 24
c2 = make(T + "vox_long_fp32_r1_s23.wav", T + "rohit_vox_long.wav", total + 0.2)
w = words(T + "rohit_vox_long.wav")
script = open(T + "long_text.txt").read().split()
norm = lambda s: re.sub(r"[^a-z']", "", s.lower().replace("-", ""))
hyp = [norm(t[2]) for t in w]; hyp_j = []
i = 0                                  # join whisper's "twenty" "two" back to the script's "Twenty-two"
while i < len(w):
    if i + 1 < len(w) and hyp[i] + hyp[i + 1] in {norm(s) for s in script}:
        hyp_j.append((w[i][0], w[i + 1][1], hyp[i] + hyp[i + 1])); i += 2
    else:
        hyp_j.append((w[i][0], w[i][1], hyp[i])); i += 1
sm = difflib.SequenceMatcher(a=[norm(s) for s in script], b=[h[2] for h in hyp_j], autojunk=False)
timed = [None] * len(script)
for a, b, k in sm.get_matching_blocks():
    for j in range(k): timed[a + j] = (hyp_j[b + j][0], hyp_j[b + j][1])
for j in range(len(script)):           # fill any unmatched word from its neighbours
    if timed[j] is None: timed[j] = timed[j - 1] if j else (0, 0)
out = dict(lead_cut_d1=c1, lead_cut_long=c2, shots=n, chain_s=total,
           words=[(round(a, 3), round(b, 3), s) for (a, b), s in zip(timed, script)])
json.dump(out, open(T + "vox_long_words.json", "w"), indent=0)
print("lead cut d1", round(c1, 2), "long", round(c2, 2), "| chain", round(total, 2), "s, last word ends", out["words"][-1][1],
      "| unmatched", sum(1 for x in sm.get_opcodes() if x[0] != "equal"))
