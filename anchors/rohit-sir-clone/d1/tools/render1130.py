"""2026-11-29 likeness tests: new references from the real video, same voice B master, seed 42, normal settings.
t1 = new pictures + new prompt; t2 = t1 + 3 s speaking reference video; t3 = t2 with First Block Cache off;
r2 = de-glared pictures + 8 s speaking clip WITH his separated voice + sign-free studio picture for 9:16.
usage: render1130.py wide:t1 wide:t2 wide:t3 portrait:t2 [--pause] [--dry]"""
import os, json, sys, time, datetime, pathlib, shutil, subprocess
sys.path.insert(0, "/home/trijya-7/anchor-studio/studio-app")
from pipeline.orchestrator import comfy, gpu

# 2026-12-01 lesson: comfy.kill() pkills every "main.py --listen" and so killed rig-grow-video's ComfyUI on :8189, and gpu.pause()
# SIGTERMed rig-grow-engine's :8188 and relaunched it without its tmux session or log. For these tests: kill only our own :8199
# ComfyUI, and leave rig-grow's servers alone (work alongside other teams' GPU services; we start only when the GPU is free).
def _kill_ours(log=print):
    subprocess.run(["pkill", "-9", "-f", "[m]ain.py --listen 0.0.0.0 --port 8199"])
    log("ComfyUI killed (ours, :8199 only)")
comfy.kill = _kill_ours
gpu.LEAVE_ALONE = (*gpu.LEAVE_ALONE, "rig-grow")

D = pathlib.Path("/home/trijya-7/anchor-studio/rohit_voice_1128")
L = D / "likeness_1130"
CIN = pathlib.Path("/home/trijya-7/anchor-studio/repos/ComfyUI-v038/input")
STUDIO, FACE, CLIP, WAV = "rohit_studio_1130.png", "rohit_face_1130.png", "rohit_speaking_1130.mp4", "rohitB1129_master.wav"
R4_CLIP = "rohit_speaking6_r4.mp4"   # 14:27.5-14:33.5 of the Nuremberg video: his most expressive stretch, de-glared, his voice
R2 = {"wide": "studio_wide_r2.png", "portrait": "studio_port_r2.png", "face": "face_r2.png", "clip": "rohit_speaking8_r2.mp4", "face3": "face_r3.png"}

CLOTHES = ("a light grey suit, a pale pink-white shirt, a grey and white small-checked tie, a black-and-white checked pocket square "
           "and a small black lapel mic on his lapel")
MOUTH = ("When he speaks his mouth opens only a little, in small, rounded shapes; his upper lip covers most of his upper teeth and his "
         "lower teeth stay hidden, and the little of his teeth that shows is natural off-white, never bright white. His lips are full "
         "and natural and the corners of his mouth stay clean and sharp. The lenses of his glasses are clear, with no reflections")
MOUTH3 = ("When he speaks his lips stay close together and his mouth opens only a little, in small, rounded shapes. His upper lip sits "
          "low and covers most of his upper teeth: at most a thin strip of the biting edge of his upper teeth shows, never the full height "
          "of the teeth and never the gums, and his lower teeth stay hidden behind his lower lip. The little of his teeth that shows is "
          "natural off-white, never bright white. His lips are full and natural and the corners of his mouth stay clean and sharp. The "
          "lenses of his glasses are clear, with no reflections")
VID = "<Video 1> shows this same man speaking: he moves his mouth, lips and face exactly as in <Video 1>. "
VID2 = ("<Video 1>, with its soundtrack <Audio 1>, shows this same man speaking: for every sound he shapes his mouth and lips exactly "
        "as in <Video 1>, with the same small mouth openings and the same small amount of teeth showing. ")

VID4 = ("<Video 1>, with its soundtrack <Audio 1>, shows this same man speaking: his face lives exactly as in <Video 1> while he "
        "talks - his brows drawing together, his eyes narrowing, his lips pressing together at the end of a phrase, the small lifts and "
        "nods of his head - with the same small mouth openings and only a thin strip of teeth showing. ")
SKIN4 = ("His skin is smooth and even at rest, and his forehead creases only briefly while his brows move. ")
PERF = ("He is a real, present person telling grave news, not reading it: his face is alive and changes with the meaning of every "
        "phrase, in small, natural, restrained movements, never a fixed stare and never a repeating rhythm. He blinks naturally and "
        "irregularly, full quick blinks, mostly at the ends of phrases and just before a new thought, never on a steady beat. His eyes "
        "hold the camera on the key facts with tiny natural movements, and now and then glance briefly aside and back. As he opens with "
        "\"Emergency services are currently managing the scene\" his chin lifts slightly and his brows rise a touch. On \"the "
        "residential tower\" his brows draw together and his eyes narrow with concern, his head dips in a small nod on \"tower\", and "
        "at the full stop he presses his lips together for a moment and takes a small visible breath. On \"The Kyiv Oblast Military "
        "Administration\" his face is steady and serious. On \"is assessing the full extent\" his brows knit again and his eyes narrow "
        "as he weighs the words, with a small downward nod on \"full\". On \"the damage to enterprises\" the corners of his mouth turn "
        "down slightly and his face becomes grave, and he ends with a brief press of his lips. Each brow movement starts a moment before "
        "the word it belongs to. His head moves in small, unhurried movements that follow his phrasing - a slight lift at the start of a "
        "sentence, small nods on stressed words, a brief settle and hold at each full stop - and it never sways or tilts from side to "
        "side. The muscles around his eyes, his cheeks and the folds beside his mouth move naturally with every expression. ")

# ---- round 5 (2026-12-01): blink count, softer frown, teeth levers that leave the face free ----
R5 = {"mouthclip": "rohit_mouth8_r5.mp4", "mouthpic": "rohit_mouths_r5.png"}
BLINK5 = ("He blinks only three or four times in the whole shot, each a single quick blink at a full stop or a long pause; between "
          "blinks his eyes stay open, calm and steady, never squinting and never half-closing. ")
PERF5 = ("He is a real, present person telling grave news, not reading it: his face is alive and changes with the meaning of every "
         "phrase, in small, natural, restrained movements, never a fixed stare and never a repeating rhythm. " + BLINK5 +
         "His eyes hold the camera on the key facts, and now and then glance briefly aside and back. As he opens with \"Emergency "
         "services are currently managing the scene\" his chin lifts slightly and his brows rise a touch. On \"the residential "
         "tower\" his brows draw together briefly and slightly with concern and relax straight away, his head dips in a small nod on "
         "\"tower\", and at the full stop he presses his lips together for a moment and takes a small visible breath. On \"The Kyiv "
         "Oblast Military Administration\" his face is steady and serious. On \"is assessing the full extent\" his face is focused "
         "and serious, with a small downward nod on \"full\". On \"the damage to enterprises\" the corners of his mouth turn down "
         "slightly and his face becomes grave, and he ends with a brief press of his lips. His forehead stays smooth; any frown is slight "
         "and brief. His head moves in small, unhurried movements that follow his phrasing - a slight lift at the start of a sentence, "
         "small nods on stressed words, a brief settle and hold at each full stop - and it never sways or tilts from side to side. The "
         "muscles of his cheeks and the folds beside his mouth move naturally as he speaks. ")
MOUTHVID5 = ("<Video 1>, with its soundtrack <Audio 1>, is a close-up of this same man's mouth while he speaks: his lips, mouth openings "
             "and teeth move exactly as in <Video 1> - small openings, his upper lip low over his upper teeth, only a thin strip of "
             "teeth showing. ")
MOUTHPIC5 = ("<Picture 3> shows close-ups of this same man's mouth while he speaks: whenever his mouth opens, his lips and teeth look "
             "exactly as in <Picture 3> - his upper lip low over his upper teeth and only a thin strip of teeth showing. ")

# ---- round 6 (drafted 2026-12-01): the official six-section Ref2VA format (MiniMax-H3 skills/h3-prompt-writing/references/ref-en.txt).
# The anchor is a <Subject> built from the photo (look) + his normal speaking clip (mouth movement ONLY); positive wording, no "never".
# r6a = photo + rohit_speaking6_r4.mp4 (r4a clip; the 8 s clip is ~112k tokens, at the 24 GB edge, OOMed 12-01) with its soundtrack; r6b = same prompt without the clip (shows what the format alone does).
def six(clip):
    subj = ("<Subject 1> is the senior male television news anchor whose face, facial structure, skin tone, eyebrows, eyes, nose, lips, "
            "thin rimless glasses, short neat light grey hair, build, age and clothes come from <Picture 2>"
            + (", and whose mouth movements while speaking come from <Video 1>." if clip else "."))
    defs = ("subject_definitions:\n" + subj + "\n<Picture 1> is the composition anchor for [Shot 1], defining the camera position, framing, "
            "studio set, lighting, and where and at what size the anchor stands."
            + ("\n<Audio 1> is the synchronized speech track of <Video 1> in <Subject 1> (S1)'s own voice; it is referenced only for how "
               "his mouth shapes each sound." if clip else ""))
    summ = ("summary:\n[reference generation" + (" + audio reference" if clip else "") + "] A single static medium shot in which "
            "<Subject 1> (S1), standing in the dark broadcast studio framed as in <Picture 1>, delivers a grave news update straight to "
            "camera. <Picture 1> fixes the composition and <Subject 1> takes his appearance from <Picture 2>"
            + (", his speaking mouth movements from <Video 1>, and <Audio 1> guides how each sound shapes his mouth." if clip else "."))
    ret = ("retention_analysis:\n<Picture 1> ([Shot 1] composition anchor): fully_preserved - the camera position, medium framing, studio set, "
           "sign, light strips, skyline screen, lighting, and the anchor's place and size in frame are retained.\n"
           + ("<Subject 1> (appears in [Shot 1]): partially_preserved - his face, glasses, hair, build, age and clothes from <Picture 2> are "
              "fully retained; from <Video 1> only his mouth movements while speaking are transferred, and his brows, eyes, head pose, "
              "framing, lighting and lens reflections in <Video 1> are not used.\n<Video 1> (source of <Subject 1>'s mouth movements): "
              "weak_reference - its framing, camera distance, background and lighting are not used.\n<Audio 1>: reference - only the "
              "pairing of his speech sounds with his mouth shapes is referenced; the signal is not copied."
              if clip else
              "<Subject 1> (appears in [Shot 1]): fully_preserved - his face, glasses, hair, build, age and clothes from <Picture 2> are "
              "retained."))
    mouth = ("He speaks with the mouth movements of <Video 1>: his lips" if clip else "When he speaks, his lips")
    desc = ("detailed_description:\nThe target video is a realistic live television news broadcast with dark studio lighting, true-to-life "
            "colour and a completely static camera.\n[Shot 1] A medium static shot framed as in <Picture 1> shows the dark broadcast "
            "studio, with the DEMOCRACY NEWS LIVE sign on the glass door on the left, red and blue light strips, and a large screen of a "
            "blue night city skyline over water on the right. <Subject 1> (S1) stands where and at the size he stands in <Picture 1>, "
            "seen from the waist up and facing the camera: short, neat, light grey hair combed back and smooth, thin rimless glasses with "
            "clear lenses, smooth even skin, a light grey suit, a pale pink-white shirt, a grey and white small-checked tie, a "
            "black-and-white checked pocket square and a small black lapel mic. His arms hang relaxed and his hands rest still. "
            + mouth + " stay soft and close together, each word forms a small, rounded opening, and his upper lip rests low over his "
            "upper teeth, so the opening shows mostly the dark of his mouth with only the lower edges of his upper teeth. His face is "
            "alive and calm, changing with the meaning of each phrase in small, natural movements. He blinks three or four times in the "
            "whole shot, each a single quick blink at a full stop or pause; between blinks his eyes stay open and steady on the camera, "
            "now and then glancing briefly aside and back. His chin lifts slightly and his brows rise a touch as <Subject 1> (S1) says in "
            "a measured, serious voice, <d>[English]Emergency services are currently managing the scene at the residential tower.</d> On "
            "\"residential tower\" his brows draw together briefly with concern and relax again, and his head dips in a small nod on "
            "\"tower\". At the full stop he presses his lips together for a moment and takes a small visible breath. His face settles, "
            "steady and focused, as he continues, <d>[English]The Kyiv Oblast Military Administration is assessing the full extent of "
            "the damage to enterprises and infrastructure across the wider region.</d> His head gives a small downward nod on \"full\", "
            "the corners of his mouth turn down slightly on \"damage to enterprises\", and he ends with a brief press of his lips. His "
            "forehead stays smooth; his head moves in small, unhurried lifts and nods that follow his phrasing and settles at each full "
            "stop. The muscles of his cheeks and the folds beside his mouth move naturally as he speaks. The camera holds the same framing "
            "for the whole shot, and he keeps the same position and size in frame.")
    return "\n\n".join((defs, summ, ret, desc))

# D1: his real voice, Nuremberg 12:31.5-12:45.17 (speech-dense, ends on a pause, no overlap with the 14:27.5 clip), loudness-matched to voice B
WAV_D1 = "rohit_real_d1.wav"
# r6g (12-04): D1 (real voice, no pause >= 0.3 s) had no jump at 5.6 s; r6f jumps at the end of voice B's 0.50 s pause (5.16-5.67 s).
# r6g = r6f with that pause cut to 0.25 s by removing silence only (5.415-5.665 s), end padded back to 13.667 s. The voice itself is untouched.
WAV_G = "rohitB1129_p25.wav"

# 2026-12-03: every seed-42 render (r2..r6b, portrait too) jumps at frame 135 (5.625 s) = where the SECOND <d> line starts.
# The main pipeline asserts exactly one <d> per shot and never shows it. r6f / d1 = r6a with the whole read in ONE <d> line;
# the in-between acting beats move after it, unchanged in content.
R6F_BEATS = ("His chin lifts slightly and his brows rise a touch as <Subject 1> (S1) says in a measured, serious voice, <d>[English]Emergency "
             "services are currently managing the scene at the residential tower. The Kyiv Oblast Military Administration is assessing the "
             "full extent of the damage to enterprises and infrastructure across the wider region.</d> On \"residential tower\" his brows "
             "draw together briefly with concern and relax again, and his head dips in a small nod on \"tower\". At the full stop he presses "
             "his lips together for a moment and takes a small visible breath, and his face settles, steady and focused. His head gives a "
             "small downward nod on \"full\", the corners of his mouth turn down slightly on \"damage to enterprises\", and he ends with a "
             "brief press of his lips.")
D1_BEATS = ("His chin lifts slightly and his brows rise a touch as <Subject 1> (S1) says in a measured, serious voice, <d>[English]These are not "
            "commentators. These are researchers. People who spent their careers studying how free societies lose their freedom. I'm not "
            "saying these countries are Nazi Germany.</d> His head dips in a small nod on \"researchers\", and on \"lose their freedom\" his "
            "brows draw together briefly with concern and relax again. At the full stop he presses his lips together for a moment and takes a "
            "small visible breath, and his face settles, steady and focused. His head gives a small downward nod on \"not\", the corners of "
            "his mouth turn down slightly on \"Nazi Germany\", and he ends with a brief press of his lips.")

# 9:16 (kind "port", 736x1280): <Picture 1> = studio_port_r2.png, an empty skyline plate, so the framing lines describe a centred anchor
PORT_SWAPS = [
    ("<Picture 1> is the composition anchor for [Shot 1], defining the camera position, framing, studio set, lighting, and where and at what "
     "size the anchor stands.",
     "<Picture 1> is the studio background for [Shot 1], a vertical 9:16 frame: the blue night city skyline screen, lighting and colour of "
     "the set. It shows no person; <Subject 1> stands in front of it."),
    ("standing in the dark broadcast studio framed as in <Picture 1>",
     "standing in front of the studio skyline screen of <Picture 1> in a vertical 9:16 frame"),
    ("<Picture 1> fixes the composition", "<Picture 1> fixes the studio background"),
    ("<Picture 1> ([Shot 1] composition anchor): fully_preserved - the camera position, medium framing, studio set, sign, light strips, "
     "skyline screen, lighting, and the anchor's place and size in frame are retained.",
     "<Picture 1> ([Shot 1] studio background): fully_preserved - the skyline screen, light strip, lighting and colour are retained, and "
     "the anchor is added in front of it."),
    ("[Shot 1] A medium static shot framed as in <Picture 1> shows the dark broadcast studio, with the DEMOCRACY NEWS LIVE sign on the "
     "glass door on the left, red and blue light strips, and a large screen of a blue night city skyline over water on the right. "
     "<Subject 1> (S1) stands where and at the size he stands in <Picture 1>, seen from the waist up and facing the camera:",
     "[Shot 1] A vertical 9:16 medium static shot in the dark broadcast studio of <Picture 1>: a large screen of a blue night city skyline "
     "over water fills the background behind him, under a thin blue light strip. <Subject 1> (S1) stands in the exact centre of the frame, "
     "seen from the waist up and facing the camera, his head in the upper third of the frame:"),
]

def ident(video, mouth=MOUTH):
    if video == "r4":
        return ("He is the real male television news anchor (S1) shown in <Picture 2>. <Picture 2> is the identity reference for the "
                "anchor - keep exactly that person's face, facial structure, skin tone, eyebrows, eyes, nose, lips, thin rimless glasses, "
                "build and age. " + SKIN4 + "His hair is exactly as in <Picture 2>: short, neat, light grey, combed back and smooth, close "
                "at the sides, with no frizz and no flyaway strands. " + (VID4 if video else "") + mouth)
    if video == "r4_noclip":
        return ident("r4", mouth).replace(VID4, "")
    if video in ("r5a", "r5c", "r5d"):
        extra = {"r5a": "", "r5c": MOUTHVID5, "r5d": MOUTHPIC5}[video]
        return ident("r4_noclip", mouth).replace(mouth, extra + mouth)
    vid = VID2 if video == "r2" else VID
    return ("He is the real male television news anchor (S1) shown in <Picture 2>. <Picture 2> is the identity reference for the anchor - "
            "keep exactly that person's face, facial structure, skin tone, eyebrows, eyes, nose, lips, thin rimless glasses, build and age. "
            "His forehead and brow stay relaxed and smooth, never frowning or knitted. His hair is exactly as in <Picture 2>: short, neat, "
            "light grey, combed back and smooth, close at the sides, with no frizz and no flyaway strands. " + (vid if video else "") + mouth)

HANDS = ("He gestures only when a phrase truly calls for it, and each gesture is different and matches the meaning and emotion of the words "
         "he is saying at that moment; he never repeats the same hand movement and never moves his hands in a loop or rhythm. ")
STATIC = ("The camera holds a completely static shot (Static Shot) with no zoom, push, pan, tilt or movement of any kind, and the anchor "
          "keeps the same position and size in frame throughout, with zero drift. ")

def head(kind, video, mouth=MOUTH):
    if kind == "wide":
        return ("integrated_multimodal_description:\n[Shot 1] Live-action, cinematic, a medium Static Shot framed exactly as in <Picture 1>. "
                "<Picture 1> is the reference for the studio set, camera position, framing, lighting and the anchor's position: the dark "
                "broadcast studio with the DEMOCRACY NEWS LIVE sign on the glass door on the left, red and blue light strips, and a large "
                "screen of a blue night city skyline over water on the right. The anchor stands exactly where and at exactly the size he "
                "stands in <Picture 1>, seen from the waist up. Keep this exact framing, camera distance and layout. " + ident(video, mouth) +
                ". He wears exactly the clothes of <Picture 2>: " + CLOTHES + ". He stands upright with his arms relaxed and his hands "
                "held still and at rest by default. " + HANDS + STATIC)
    return ("integrated_multimodal_description:\n[Shot 1] Live-action, cinematic, vertical 9:16 portrait frame, a centred medium Static Shot "
            "of a news anchor seated behind a polished wooden desk, framed from just above his head down to the desk top, his forearms and "
            "both hands resting on the desk in the lower part of the frame. He sits in the exact centre of the frame, facing the camera. "
            "<Picture 1> is the reference for the studio look and lighting only: behind him is a softly out-of-focus broadcast studio with "
            "a blue night city skyline screen and red and blue light strips, like the studio of <Picture 1>, with no text, logos, signs or "
            "graphics anywhere in the frame. " + ident(video, mouth) + "; ignore the framing and pose of <Picture 2>. He wears exactly the "
            "clothes of <Picture 2>: " + CLOTHES + ". His hands stay still and at rest on the desk by default. " + HANDS +
            "Soft, even key light on his face with clean catchlights and a true-to-life skin tone. " + STATIC)

DELIVERY = ("He reads like a calm, authoritative senior news anchor: measured and serious, stressing the key words with his voice rather "
            "than with big facial movements, with small, economical mouth movements and a still, composed face. ")

def build(kind, var):
    run = f"{kind}_rohit1130_{var}"
    d1 = var == "d1"   # D1 = r6f driven by his real voice
    g = var == "r6g"
    fix = var in ("r6f", "d1", "r6g"); var = "r6a" if fix else var   # r6f = r6a with the whole read in one <d> line (cut fix)
    port = kind == "port"; kind = "wide" if port else kind
    p = json.load(open(D / "render/a1/render_a1_st_seed.json")); p = p.get("prompt", p)
    r6 = var in ("r6a", "r6b")
    r5 = var in ("r5a", "r5c", "r5d")
    r4 = var in ("r4a", "r4b") or r5 or r6                   # r4a = r3a + living-face prompt + expressive clip; r4b = same, photo only
    r3 = var in ("r3a", "r3b") or r4                    # r3a = r2 + teeth-height prompt + sign-free face crop; r3b = same, photo only (no clip)
    r2 = var == "r2" or var == "r3a"
    p["137"]["inputs"]["image"] = R2["portrait"] if port else R2[kind] if (r2 or r3) else STUDIO   # <Picture 1> studio / framing
    p["138"]["inputs"]["image"] = R2["face3"] if r3 else R2["face"] if r2 else FACE   # <Picture 2> identity
    p["1945"]["inputs"]["image"] = p["138"]["inputs"]["image"]
    video = {"r4a": "r4", "r4b": "r4_noclip", "r5a": "r5a", "r5c": "r5c", "r5d": "r5d", "r6a": "r6a", "r6b": "r6b"}.get(var) or ("r2" if r2 else var in ("t2", "t3"))
    if var == "r5d":
        p["9811"] = {"class_type": "LoadImage", "inputs": {"image": R5["mouthpic"]}}
        p["110"]["inputs"]["ref_images.ref_image_2"] = ["9811", 0]
    if video and video not in ("r4_noclip", "r5a", "r5d", "r6b"):
        p["9801"] = {"class_type": "LoadVideo", "inputs": {"file": R5["mouthclip"] if var == "r5c" else R4_CLIP if var in ("r4a", "r6a") else R2["clip"] if r2 else CLIP}}
        p["9802"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["9801", 0]}}
        p["110"]["inputs"]["ref_videos.ref_video_0"] = ["9802", 0]
        if r2 or var in ("r4a", "r5c", "r6a"):
            p["110"]["inputs"]["ref_video_audios.ref_video_audio_0"] = ["9802", 1]
    if var == "t3":                                # First Block Cache off
        del p["9300"]
        for n in ("121", "123"):
            p[n]["inputs"]["model"] = ["9700", 0]
    plan = json.loads(p["1700"]["inputs"]["plan_json"])
    old = plan["shots"][0]["prompt"]
    if r6:   # official six-section format; soundscape and music sections kept word for word from earlier rounds
        plan["shots"][0]["prompt"] = six(var == "r6a") + old[old.index("\n\noverall_soundscape:"):]
    else:
        plan["shots"][0]["prompt"] = head(kind, video, MOUTH3 if r3 else MOUTH) + (PERF5 if r5 else PERF if r4 else DELIVERY) + old[old.index("The anchor (S1) says"):]
    p["1700"]["inputs"].update(plan_json=json.dumps(plan, indent=2), run_name=run)
    p["1706"]["inputs"]["filename"] = run
    p["1951a"]["inputs"]["audio"] = WAV_D1 if d1 else WAV_G if g else WAV
    sh = plan["shots"][0]
    if fix:
        a, b = sh["prompt"].index("His chin lifts slightly"), sh["prompt"].index("brief press of his lips.") + len("brief press of his lips.")
        sh["prompt"] = sh["prompt"][:a] + (D1_BEATS if d1 else R6F_BEATS) + sh["prompt"][b:]
        assert sh["prompt"].count("<d>") == 1, "one <d> line per shot (main-pipeline rule)"
        assert not d1 or ("Kyiv" not in sh["prompt"] and "residential" not in sh["prompt"])
    if port:
        for o, n in PORT_SWAPS:
            assert sh["prompt"].count(o) == 1, o[:50]; sh["prompt"] = sh["prompt"].replace(o, n)
        assert "DEMOCRACY NEWS LIVE" not in sh["prompt"]
        p["1700"]["inputs"].update(width=736, height=1280)   # user 12-03: 9:16 at the 16:9 resolution turned upright, same settings as 16:9
    p["1700"]["inputs"]["plan_json"] = json.dumps(plan, indent=2)
    if os.environ.get("FFN_CHUNKS"):
        # 12-03: D1 hit OOM in an int8 FFN linear at 107,827 tokens (r6f passed with the same count: borderline).
        # KJ ChunkFeedForward is exact (rows independent, per-row int8 quant) and only lowers the FFN peak.
        p["9812"] = {"class_type": "MiniMaxChunkFeedForward", "inputs": {"model": ["9700", 0], "chunks": int(os.environ["FFN_CHUNKS"]), "seq_threshold": 4096}}
        p["9300"]["inputs"]["model"] = ["9812", 0]
    if kind == "portrait":
        p["1700"]["inputs"].update(width=736, height=1280)
    job = L / f"{run}_job.json"; job.write_text(json.dumps({"prompt": p}, indent=1))
    return run, job, plan["shots"][0]

runs = [a.split(":") for a in sys.argv[1:] if not a.startswith("--")]
L.mkdir(exist_ok=True)
for f in (STUDIO, FACE, CLIP, R4_CLIP, *R2.values(), *R5.values()):
    shutil.copy2(L / f, CIN / f)
shutil.copy2(D / "master_B_1129.wav", CIN / WAV)
shutil.copy2(L / WAV_D1, CIN / WAV_D1)
shutil.copy2(D / "master_B_1129_p25.wav", CIN / WAV_G)
jobs = [build(k, v) for k, v in runs]
for run, job, shot in jobs:
    print("job ok", run, shot["seed"], shot["length"], flush=True)
if "--dry" in sys.argv:
    print(jobs[-1][2]["prompt"]); sys.exit()

rec = L / "gpu_record_1130.json"
try:
    if "--pause" in sys.argv:
        # backup restore timer: 140 min (r6f + d1 + 9:16 ~ 35 min), so the paused services come back soon even if this script is killed (r5c lesson)
        gpu.pause(rec, (datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=140)).strftime("%Y-%m-%d %H:%M:%S UTC"))
    for run, job, _ in jobs:
        mon = subprocess.Popen(["nvidia-smi", "--query-gpu=timestamp,memory.used,utilization.gpu,temperature.gpu,power.draw",
                                "--format=csv,noheader", "-l", "15"], stdout=open(L / f"{run}_gpu.csv", "w"))
        try:
            comfy.start()
            pid = comfy.submit(job); print("submitted", run, pid, time.strftime("%H:%M:%S"), flush=True)
            ok, secs, err = comfy.wait(pid, time.time() + 110 * 60)
            print("RESULT", run, ok, round(secs), err, flush=True)
            if ok:
                shutil.copy2(comfy.newest(f"h3_chains/{run}/final/*.mp4"), L / f"{run}.mp4")
        finally:
            comfy.kill(); mon.terminate()
finally:
    if "--pause" in sys.argv:
        gpu.restore(rec)
    print("finished", flush=True)
