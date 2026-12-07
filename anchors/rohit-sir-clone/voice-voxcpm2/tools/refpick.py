"""Pick reference windows for the 12-07 clone test: solo-talk clips (>=640 s), outside the D1 hold-out, scored by how close
their pace / pauses / pitch range are to his real D1 read (articulation 4.25 syl/s, p5-p95 pitch 13-14.5 st, no pause >=0.3 s)."""
import json, numpy as np, parselmouth, sys
sys.path.insert(0, "/home/trijya-7/rohit_voice_clone")
from vanalyze import syl
W = json.load(open("nuremberg_words.json"))
rows = [l.rstrip("\n").split("|") for l in open("metadata.csv")]
out = []
for f, text, src, a, b, sim in rows:
    a, b, sim = float(a), float(b), float(sim)
    if src != "nuremberg" or a < 640 or not (6 <= b - a <= 15) or sim < 0.88 or (a < 772.5 and b > 739.6): continue
    ws = [w for w in W if w[0] >= a - 0.05 and w[1] <= b + 0.05]
    if len(ws) < 8: continue
    gaps = [ws[i + 1][0] - ws[i][1] for i in range(len(ws) - 1)]
    speech = sum(w[1] - w[0] for w in ws) + sum(g for g in gaps if g < 0.1)
    art = sum(syl(w[2].strip()) for w in ws) / speech
    p = parselmouth.Sound(f"clips/{f}").to_pitch(time_step=0.01, pitch_floor=60, pitch_ceiling=300).selected_array["frequency"]
    s = 12 * np.log2(p[p > 0] / 100); rng = np.percentile(s, 95) - np.percentile(s, 5)
    lead = ws[0][0] - a
    cost = abs(art - 4.25) / 0.25 + max(0, 13 - rng) / 0.5 + max(0, rng - 15) / 0.5 + 3 * (max(gaps) >= 0.3) + (lead > 0.3)
    out.append(dict(file=f, start=a, dur=round(b - a, 2), sim=sim, artic=round(art, 2), f0_rng=round(rng, 1),
                    max_gap=round(max(gaps), 2), lead=round(lead, 2), cost=round(cost, 2), text=text))
out.sort(key=lambda r: r["cost"])
json.dump(out, open("refpick.json", "w"), indent=1)
for r in out[:15]: print({k: r[k] for k in ("file", "dur", "sim", "artic", "f0_rng", "max_gap", "lead", "cost")}, r["text"][:70])
