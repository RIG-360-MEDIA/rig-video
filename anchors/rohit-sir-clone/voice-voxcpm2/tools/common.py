"""12-07 same-text clone test: shared setup. Text = the D1 words; refs = 3 solo-talk clips chosen by refpick.py."""
import subprocess, pathlib
H = pathlib.Path.home()
D = H / "rohit_voice_clone"
OUT = D / "test1207"
TEXT = ("These are not commentators. These are researchers. People who spent their careers studying how free societies "
        "lose their freedom. I'm not saying these countries are Nazi Germany.")
REFS = {"r1": "nuremberg_0806.39.wav", "r2": "nuremberg_0772.91.wav", "r3": "nuremberg_0699.53.wav"}
SEEDS = [11, 23, 41]
META = {l.split("|")[0]: l.split("|")[1] for l in open(D / "metadata.csv")}


def ref_path(k): return str(D / "clips" / REFS[k])


def ref_text(k): return META[REFS[k]]


def free_mib():
    return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True).stdout.split()[0])
