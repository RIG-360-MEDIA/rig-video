"""Fake Chatterbox: config.json -> takes/<anchor>_ex.._cfg.._<label>_s<seed>.wav (tone bursts as long as the words would
take at 2.6 words/s) + takes.json. $SIM/faults.json "voice": {"fail": true} exits 1, {"hang": true} never ends."""
import json, os, pathlib, sys, time
import numpy as np, soundfile as sf
f = json.load(open(os.environ["SIM"] + "/faults.json")).get("voice", {})
if f.get("hang"):
    while True:
        time.sleep(3600)
if f.get("fail"):
    sys.exit("sim: chatterbox failed")
c = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
takes, sr = [], 24000
for label, text in c["scripts"].items():
    for seed in c["seeds"]:
        n = max(2.0, len(text.split()) / 2.6) * (1 + (seed % 7) / 100)
        t = np.arange(int(n * sr)) / sr
        x = (0.3 * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))).astype("float32")
        x = np.concatenate([np.zeros(int(0.2 * sr), "float32"), x, np.zeros(int(0.3 * sr), "float32")])
        name = f"{c['anchor']}_ex{c['exaggeration'][0]}_cfg{c['cfg_weight'][0]}_{label}_s{seed}.wav"
        sf.write(out / name, x, sr)
        takes.append({"take": name, "anchor": c["anchor"], "script_label": label, "script": text})
(out / "takes.json").write_text(json.dumps({"takes": takes}))
print("TAKES DONE")
