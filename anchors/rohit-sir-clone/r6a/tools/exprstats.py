"""Expression-liveness metrics from facetrack.py output + the video's audio.
usage: exprstats.py name=track.json:video.mp4 ...   real is split into 13.67 s windows"""
import sys, json, subprocess, numpy as np
from scipy.signal import find_peaks
WIN = 13.67

def audio_env(video, rate=100):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
    a = np.frombuffer(pcm, np.int16).astype(float) / 32768; hop = 16000 // rate
    rms = np.sqrt(np.convolve(a ** 2, np.ones(hop * 3) / (hop * 3), "same")[::hop] + 1e-10)
    db = 20 * np.log10(rms); sm = np.convolve(db, np.ones(5) / 5, "same")
    on = np.diff(sm, prepend=sm[0]); speech = db > np.percentile(db, 95) - 30
    pk, _ = find_peaks(on, height=np.percentile(on[speech], 85) if speech.any() else 1, distance=15)   # stressed-syllable onsets
    return pk / rate, speech, rate

def sig(rows, *keys): return np.array([np.mean([r[k] for k in keys]) for r in rows])

def events(x, t, prom, dist_s, fps):
    sm = np.convolve(x, np.ones(3) / 3, "same")
    pk, _ = find_peaks(sm, prominence=prom, distance=max(1, int(dist_s * fps)))
    return t[pk]

def cv(ts): d = np.diff(ts); return float(np.std(d) / np.mean(d)) if len(d) > 2 else None
def near(ev, stress, w=0.35): return float(np.mean([np.min(np.abs(stress - e)) <= w for e in ev])) if len(ev) and len(stress) else None

def metrics(rows, fps, stress):
    t = np.array([r["t"] for r in rows]); dur = t[-1] - t[0] + 1 / fps; per_min = 60 / dur
    blink = sig(rows, "eyeBlinkLeft", "eyeBlinkRight"); thr = np.median(blink) + 0.5 * (np.percentile(blink, 99) - np.median(blink))
    b_on = t[1:][(blink[1:] > max(thr, 0.35)) & (blink[:-1] <= max(thr, 0.35))]
    b_on = b_on[np.insert(np.diff(b_on) > 0.2, 0, True)] if len(b_on) else b_on
    brow_up = sig(rows, "browInnerUp", "browOuterUpLeft", "browOuterUpRight"); brow_dn = sig(rows, "browDownLeft", "browDownRight")
    squint = sig(rows, "eyeSquintLeft", "eyeSquintRight"); cheek = sig(rows, "cheekSquintLeft", "cheekSquintRight")
    smile = sig(rows, "mouthSmileLeft", "mouthSmileRight"); press = sig(rows, "mouthPressLeft", "mouthPressRight")
    wide = sig(rows, "eyeWideLeft", "eyeWideRight")
    gaze_h = sig(rows, "eyeLookOutLeft", "eyeLookInRight") - sig(rows, "eyeLookInLeft", "eyeLookOutRight")
    pitch, yaw, roll = (np.array([r[k] for r in rows]) for k in ("pitch", "yaw", "roll"))
    ang_v = np.sqrt(np.diff(pitch) ** 2 + np.diff(yaw) ** 2 + np.diff(roll) ** 2) * fps
    br_ev = events(brow_up, t, 0.06, 0.4, fps); nod_ev = events(-pitch, t, 1.2, 0.35, fps)
    sacc = t[1:][np.abs(np.diff(np.convolve(gaze_h, np.ones(2) / 2, "same"))) > 0.08]
    sacc = sacc[np.insert(np.diff(sacc) > 0.25, 0, True)] if len(sacc) else sacc
    r = lambda v, n=2: None if v is None else round(float(v), n)
    return {
        "blinks/min": r(len(b_on) * per_min, 1), "blink interval CV": r(cv(b_on)),
        "brow raises/min": r(len(br_ev) * per_min, 1), "brow-up range (p95-p5)": r(np.percentile(brow_up, 95) - np.percentile(brow_up, 5), 3),
        "brow raises on stressed syllable": r(near(br_ev, stress)), "brow raise interval CV": r(cv(br_ev)),
        "brow-down (frown) range": r(np.percentile(brow_dn, 95) - np.percentile(brow_dn, 5), 3),
        "eye-wide range": r(np.percentile(wide, 95) - np.percentile(wide, 5), 3),
        "eye-squint range": r(np.percentile(squint, 95) - np.percentile(squint, 5), 3), "cheek-squint range": r(np.percentile(cheek, 95) - np.percentile(cheek, 5), 3),
        "smile mean": r(smile.mean(), 3), "smile range": r(np.percentile(smile, 95) - np.percentile(smile, 5), 3),
        "lip-press range": r(np.percentile(press, 95) - np.percentile(press, 5), 3),
        "gaze shifts/min": r(len(sacc) * per_min, 1),
        "head pitch sd (deg)": r(pitch.std(), 2), "head yaw sd": r(yaw.std(), 2), "head roll sd": r(roll.std(), 2),
        "head speed mean (deg/s)": r(ang_v.mean(), 2), "nods/min": r(len(nod_ev) * per_min, 1),
        "nods on stressed syllable": r(near(nod_ev, stress)), "nod interval CV": r(cv(nod_ev)),
    }

out = {}
for arg in sys.argv[1:]:
    name, rest = arg.split("="); tj, vid = rest.split(":")
    d = json.load(open(tj)); rows = d["rows"]; fps = d["fps"]; stress, _, _ = audio_env(vid)
    if name == "real":
        T = rows[-1]["t"]; wins = []
        for s in np.arange(0, T - WIN, WIN):
            w = [x for x in rows if s <= x["t"] < s + WIN]
            if len(w) > WIN * fps * 0.9: wins.append(metrics(w, fps, stress))
        keys = wins[0].keys()
        out["real (median)"] = {k: (lambda v: round(float(np.median(v)), 3) if v else None)([w[k] for w in wins if w[k] is not None]) for k in keys}
        out["real p10-p90"] = {k: (lambda v: f"{np.percentile(v,10):.2f}-{np.percentile(v,90):.2f}" if v else None)([w[k] for w in wins if w[k] is not None]) for k in keys}
        out["real windows"] = len(wins)
    else:
        out[name] = metrics(rows, fps, stress)
json.dump(out, open("expr_stats.json", "w"), indent=1)
names = [k for k in out if k != "real windows"]
print("metric".ljust(36) + "".join(n[:16].ljust(17) for n in names))
for k in out[names[0]]:
    print(k.ljust(36) + "".join(str(out[n].get(k)).ljust(17) for n in names))
print("real windows:", out.get("real windows"))
