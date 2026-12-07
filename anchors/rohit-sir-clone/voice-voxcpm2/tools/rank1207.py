"""Rank every take by closeness to his real D1 read: mean rank over 9 measures, after a words gate.
Measures: speaker similarity; total length; articulation rate; median pitch; pitch range; 80 Hz body; pause share;
word-length correlation; pitch-contour correlation. Usage: rank1207.py scores.json [scores2.json ...]"""
import sys, json, math
S = {}
for f in sys.argv[1:]: S.update(json.load(open(f)))
real = S.pop("real")
R = dict(artic=real["pace"]["articulation_rate_syl_s"], pause=real["pace"]["pause_time_pct"], f0=real["pitch"]["median_hz"],
         rng=real["pitch"]["p5_p95_st"], low=real["timbre"]["ltas_db_re_1k"]["80Hz"])
st = lambda a, b: abs(12 * math.log2(a / b))
rows = []
for k, v in S.items():
    t = v.get("same_text") or {}
    n, of = map(int, t.get("words_matched", "0/1").split("/"))
    m = dict(sim=v["sim_real"], len=abs(1 - t.get("dur_ratio", 9)), artic=abs(v["pace"]["articulation_rate_syl_s"] - R["artic"]),
             f0=st(v["pitch"]["median_hz"], R["f0"]), rng=abs(v["pitch"]["p5_p95_st"] - R["rng"]),
             low=abs(v["timbre"]["ltas_db_re_1k"]["80Hz"] - R["low"]), pause=abs(v["pace"]["pause_time_pct"] - R["pause"]),
             durcorr=t.get("word_dur_corr", -1), f0corr=t.get("f0_contour_corr") or -1)
    rows.append(dict(take=k, words=f"{n}/{of}", ok=n >= of - 1, maxpause=t.get("max_pause_s"), **m))
higher = {"sim", "durcorr", "f0corr"}
for key in ["sim", "len", "artic", "f0", "rng", "low", "pause", "durcorr", "f0corr"]:
    order = sorted(rows, key=lambda r: -r[key] if key in higher else r[key])
    for i, r in enumerate(order): r["rk_" + key] = i + 1
for r in rows: r["score"] = sum(v for k, v in r.items() if k.startswith("rk_")) / 9
rows.sort(key=lambda r: (not r["ok"], r["score"]))
print(f"{'take':18s} words  meanrk   sim  len%  artic  f0st  rng  80Hz pause% durcorr f0corr maxpause")
for r in rows:
    print(f"{r['take']:18s} {r['words']:6s} {r['score']:5.1f} {r['sim']:6.3f} {100*r['len']:4.0f} {r['artic']:6.2f} {r['f0']:5.1f} {r['rng']:4.1f} "
          f"{r['low']:5.1f} {r['pause']:5.1f} {r['durcorr']:7.2f} {r['f0corr']:6.2f} {r['maxpause']}" + ("" if r["ok"] else "  <- words wrong"))
json.dump(rows, open("ranking.json", "w"), indent=1)
