"""Score clone takes of the SAME text against his real read (D1). usage: vmatch.py out.json real.wav anchor.wav name=take.wav ...
Global metrics come from vanalyze.analyze; the same-text metrics line words up by position (difflib on the transcripts)."""
import sys, json, re, difflib, subprocess, numpy as np, parselmouth, librosa
from vanalyze import analyze, W
from resemblyzer import VoiceEncoder, preprocess_wav

def words(path):
    segs, _ = W.transcribe(librosa.load(path, sr=16000, mono=True)[0], language="en", word_timestamps=True, beam_size=5, vad_filter=False)
    return [(w.start, w.end, re.sub(r"[^a-z']", "", w.word.lower())) for s in segs for w in s.words]

def word_f0(path, ws):
    p = parselmouth.Sound(path).to_pitch(time_step=0.01, pitch_floor=60, pitch_ceiling=300)
    t, f = p.xs(), p.selected_array["frequency"]
    out = []
    for a, b, _ in ws:
        v = f[(t >= a) & (t <= b) & (f > 0)]
        out.append(12 * np.log2(np.median(v) / 100) if len(v) else np.nan)
    return np.array(out)

def lufs(path):
    e = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1])

def same_text(ref, cand, fr, fc):
    sm = difflib.SequenceMatcher(a=[w[2] for w in ref], b=[w[2] for w in cand], autojunk=False)
    pairs = [(i + k, j + k) for i, j, n in sm.get_matching_blocks() for k in range(n)]
    if len(pairs) < 5: return {}
    I, J = map(np.array, zip(*pairs))
    dr = np.array([ref[i][1] - ref[i][0] for i in I]); dc = np.array([cand[j][1] - cand[j][0] for j in J])
    gap = lambda ws, k: ws[k + 1][0] - ws[k][1] if k + 1 < len(ws) else 0
    pr = np.array([gap(ref, i) for i in I]); pc = np.array([gap(cand, j) for j in J])
    ok = ~np.isnan(fr[I]) & ~np.isnan(fc[J])
    a, b = fr[I][ok] - np.nanmedian(fr), fc[J][ok] - np.nanmedian(fc)
    return dict(words_matched=f"{len(pairs)}/{len(ref)}", word_dur_corr=round(float(np.corrcoef(dr, dc)[0, 1]), 3),
                dur_ratio=round(float(dc.sum() / dr.sum()), 3), pause_mae_s=round(float(np.abs(pr - pc).mean()), 3),
                max_pause_s=round(float(pc.max()), 2), f0_contour_corr=round(float(np.corrcoef(a, b)[0, 1]), 3) if ok.sum() > 4 else None,
                f0_contour_rmse_st=round(float(np.sqrt(np.mean((a - b) ** 2))), 2) if ok.sum() > 4 else None)

if __name__ == "__main__":
    out_f, real, anchor = sys.argv[1:4]
    takes = dict(a.split("=", 1) for a in sys.argv[4:])
    enc = VoiceEncoder("cpu"); E = lambda p: enc.embed_utterance(preprocess_wav(p))
    e_real, e_anchor = E(real), E(anchor)
    wr = words(real); fr = word_f0(real, wr)
    res = {"real": dict(analyze(real), lufs=lufs(real), sim_real=1.0, sim_anchor=round(float(e_real @ e_anchor), 4))}
    for k, p in takes.items():
        wc = words(p); e = E(p)
        res[k] = dict(analyze(p), lufs=lufs(p), sim_real=round(float(e @ e_real), 4), sim_anchor=round(float(e @ e_anchor), 4),
                      same_text=same_text(wr, wc, fr, word_f0(p, wc)))
    json.dump(res, open(out_f, "w"), indent=1, default=float)
    cols = ["sim_real", "sim_anchor", "artic", "pause%", "F0", "F0rng", "80Hz", "creak", "LUFS", "durcorr", "durratio", "pauseMAE", "maxpause", "f0corr"]
    print(f"{'take':28s}" + "".join(f"{c:>9s}" for c in cols))
    for k, v in res.items():
        st = v.get("same_text", {}); P, F = v["pace"], v["pitch"]
        vals = [v["sim_real"], v["sim_anchor"], P["articulation_rate_syl_s"], P["pause_time_pct"], F["median_hz"], F["p5_p95_st"],
                v["timbre"]["ltas_db_re_1k"].get("80Hz"), v["quality"]["creak_end_frac"], v["lufs"],
                st.get("word_dur_corr"), st.get("dur_ratio"), st.get("pause_mae_s"), st.get("max_pause_s"), st.get("f0_contour_corr")]
        print(f"{k[:28]:28s}" + "".join(f"{'' if x is None else x:>9}" for x in vals))
