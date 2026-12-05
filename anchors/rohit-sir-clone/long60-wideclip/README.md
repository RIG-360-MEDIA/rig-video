# Rohit Sir clone: LONG-FORM BASELINE, 60 s "wideclip" + grade (2026-12-05)

**The user, 2026-12-05:** save the baseline "for all reference as well and the method and seed and prompt rules and structure and everything so that we can get the next run the same way, no issues."

This is the best long-form render so far: 60 s of Rohit Sir's **real voice** (Nuremberg 0:34.30–1:34.95) as 5 chained H3 shots.
- **No cuts:** every join and in-shot scene score is ≤ 0.017.
- **The best teeth of any render:** lower 0.019–0.024 and upper 0.008–0.010. Real is 0.014 / 0.010; D1 was 0.030 / 0.014.
- **A steady face after the grade:** face contrast stays at 40.0–40.5 in every shot, and dark pixels on his face stay at 4.0 %.

Shot 1 is **D1's recipe exactly** (`../d1/`, seed 42). Shots 2–5 add a chain on top of it.

**Final file:** `output/wide_rohit1205_long60_wideclip_graded2.mp4`. The ungraded render is `output/wide_rohit1205_long60_wideclip.mp4`.

## 1. Fixed settings (every shot, same as D1)
- **Model:**
  - H3 Ref2VA `minimax_h3_ref2va_pruned_int8_convrot.safetensors`, with LoRA `MiniMax-H3-Ref2VA-Acc-8Step_pruned_comfy.safetensors` at 1.0.
  - Text encoder: `qwen3vl_32b_minimax_h3_int8_convrot` (type minimax).
  - VAEs: video `minimax_h3_video_vae_fp16`, audio `minimax_h3_audio_vae_fp32`.
- **Sampling:** lcm / beta, 8 steps, denoise 1.0, SigmaShift video 12 / audio 3.
- **Speed nodes:** these change speed only. Keep them exactly; together they are what fits 24 GB.
  - `ModelAttentionBackend` "comfy kitchen attention".
  - `H3SparseAttentionOverride`: tau 1.0, 0.4–1.0, dense blocks "0-2, 47-49", min_tokens 12288, extra 256, sink exact_kv_and_rows. The node is in `tools/h3_sparse_override__init__.py`.
  - `MiniMaxChunkFeedForward`: chunks 4, seq_threshold 4096.
  - First Block Cache "H3 Fast — 0.10 / max 2": 0.1–0.95, no temporal guard.
- **Size:** 1280x736, 24 fps, every shot 328 frames (13.67 s).
- **Software:** ComfyUI-v038 (0.38.1) on t7 :8199, with Context-Loop 0.5.11.

## 2. Chain settings (the `MiniMaxH3ChainPlan` / `MiniMaxH3ChainPolicy` nodes 1700 / 1954)
- **Plan (1700):**
  - continuation_mode `audio_feathered_av`;
  - context_length 39, audio_context_length 39, video_blend_frames 39;
  - anchor_mode head, encode_mode video, audio_mode generated_audio;
  - crop disabled, segment_crf 20.
- **Policy (1954):** incoming_transition `soft_av`, **lock_source_audio true**, final_audio `source`, generated_continuity off, source_reference off.
- **Audio:** `MiniMaxH3SourceTimeline` with source_audio = his real voice; the assembled audio comes from the plan.
- **Seeds, per shot:**

| Shot | Seed | Frames | `<d>` line (his real words) |
|---|---|---|---|
| 1 | **42** | 328 | Not executed, not quietly imprisoned, put on trial before judges under law, with evidence presented, with a verdict rendered |
| 2 | 52000 | 328 | in public for the world to read. Twenty-two of the most powerful men in Nazi Germany sat in that dock, and the world said, |
| 3 | 52103 | 328 | what you did has a name, what you did broke laws, and no one is above these laws. They called it Nuremberg. |
| 4 | 54206 | 328 | We call it the foundation of modern international justice. And then, almost immediately, humanity began to forget what it had |
| 5 | 52103 | 328 | learned. I'm Rohit Gandhi. This is The Stance on Democracy News Live. Tonight, the most important trial in history, |

These are the main pipeline's vetted continuation seeds (`build_main.seeds(0, 4)`). The face changes along the chain come from the chain itself, not the seeds. Motion Context showed the same drift.

## 3. References
Every file here has the same md5 as the D1 inputs, except the wide clip, which is new.

| Tag | File here | ComfyUI input name | Shot 1 | Shots 2–5 |
|---|---|---|---|---|
| `<Picture 1>` studio / composition | `inputs/picture1_studio_wide_r2.png` | `studio_wide_r2.png` | yes | yes |
| `<Picture 2>` face | `inputs/picture2_face_r3.png` | `face_r3.png` | yes | yes |
| `<Video 1>` + `<Audio 1>` his speaking mouth | `inputs/video1_shot1_rohit_speaking6_r4.mp4` (6 s **chest-up**, Nuremberg 14:27.5) | `rohit_speaking6_r4.mp4` | **yes** | no |
| `<Video 1>` + `<Audio 1>` | `inputs/video1_shots2-5_rohit_wide6_768.mp4` (the same 6 s, **original wide framing**, 768x432, 145 frames) | `rohit_wide6_768.mp4` | no | **yes** |
| driving voice | `inputs/audio_rohit_real_long60.wav` | `rohit_real_long60.wav` | 0–13.67 s | the rest |

**Rules learned the hard way:**
- **The chest-up clip on shots 2–5 causes a hard cut to a close-up** (1.2 s into shot 2). Continuation shots must get the **wide** clip.
- **Keep the wide clip at 768x432.** H3 scales a 1080p reference video to about 1344x768, which adds about 26k tokens and risks running out of memory on 24 GB.
- **Use the scheduled reference nodes** (`MiniMaxH3ScheduledPictureReference` ×2 → `MiniMaxH3ScheduledVideoReference`, scenes "" = every scene, timeline_mode `restart_each_scene` → `MiniMaxH3ScheduledReferenceToVideo` with ref_image_size match).
- **The driving audio** is `ffmpeg -ss 34.30 -to 94.95 -i nuremberg.wav -af "loudnorm=I=-17:TP=-1.5:LRA=20:linear=true,aresample=24000,apad=whole_dur=<chain length + 0.2>" -ac 1 pcm_s16le`. That is 24 kHz mono, 62.03 s. Plain gain clipped his peaks, so always use D1's loudnorm.

## 4. Prompt rules and structure (`prompts/shotN_seedS.txt`, 767–931 words)
Use the official H3 six-section reference format, in this order: `subject_definitions`, `summary`, `retention_analysis`, `detailed_description`, `overall_soundscape`, `non_diegetic_music`.

**Subject definitions:**
- **`<Subject 1>`:** his face, structure, skin, brows, eyes, nose, lips, glasses, hair, build, age and clothes come from `<Picture 2>`; **his speaking mouth movements come from `<Video 1>`**.
- **`<Picture 1>`:** the composition anchor (camera, framing, set, lighting, his place and size).
- **`<Audio 1>`:** used only for how his mouth shapes each sound.

**Retention analysis:**
- `<Picture 1>` fully_preserved.
- `<Subject 1>` partially_preserved: only the mouth movement comes from the clip, and its brows, eyes, head pose, framing, lighting and lens glare are explicitly **not** used.
- `<Video 1>` weak_reference.
- `<Audio 1>` reference only.

**The mouth line**, word for word, in every shot: "his lips stay soft and close together, each word forms a small, rounded opening, and his upper lip rests low over his upper teeth, so the opening shows mostly the dark of his mouth with only the lower edges of his upper teeth."

**One `<d>[English]…</d>` line per shot:**
- It holds exactly the words of that shot's audio window.
- Don't split it into two `<d>` lines.
- Lead in with "says in a measured, serious voice," on shot 1 and "continues the read in the same measured, serious voice, saying," on shots 2–5.

**Behaviour lines (after the `<d>` line):**
- small nods on stressed words;
- brows lift a touch on key words and draw together briefly at the gravest moments;
- the face settles at each full stop, with a small visible breath;
- forehead smooth, cheeks and mouth folds move naturally;
- "The camera holds the same framing for the whole shot".

**Blinks:**
- Shot 1: "three or four times".
- Shots 2–5: "**only two or three** times", each at a full stop. Between blinks his eyes stay on the camera, with occasional brief glances aside.

**Shot 1** is D1's text with this shot's `<d>` line. Its framing words are "A medium static shot framed as in `<Picture 1>` … seen from the waist up". That is D1's wording; with Picture 1 present it renders the real wide.

**Shots 2–5 must also contain these three lines.** Without them you get a close-up at the first join; with them you get no cuts.
1. **Seam line:** "[Shot 1] continues the same live broadcast from the incoming video prefix without a seam: the same anchor, framing, studio, lighting, colour and exposure carry on unchanged, with zero drift."
2. **Continuous-take line:** "One continuous take: the camera remains completely fixed on the exact same wide framing of the whole studio as the incoming protected prefix and `<Picture 1>`, with absolutely no cut, no close-up, no zoom, push, pull, pan or movement of any kind, and no change of shot size."
3. **Real-framing line:** "The shot is a wide view of the whole studio: he stands left of centre and fills only about a third of the frame width, seen from about mid-thigh up, with his head in the upper fifth of the frame; the DEMOCRACY NEWS LIVE sign is on the glass door beside him on the left and the skyline screen fills the right half of the frame." Also say "wide", never "medium" or "waist up", and "small in the frame and seen from about mid-thigh up".

**Last shot only:** add "After his last word he stops speaking, closes his mouth and holds still, calm and steady, looking at the camera."

**Soundscape and music:** the same two paragraphs on every shot (quiet studio room tone, lapel-mic presence, faint newsroom murmur; a low news underscore well below the voice). The final audio is his source voice anyway.

## 5. How it was run (two steps, exactly as rendered)
1. **Step A, 2026-12-04** (`tools/long1204.py`, `tools/long_now.sh`, `jobs/wide_rohit1204_long60_job.json`):
   - The classic graph rendered all 5 shots (start_clip 1) with the chest-up clip on every shot.
   - **Only its shot 1 is kept.** That checkpoint `clip_0001.*` is scene 1 of the final video.
2. **Step B, 2026-12-05** (`tools/long1205e.py`, `tools/wideclip_now.sh`, `jobs/wide_rohit1205_long60_wideclip_job.json`):
   - The scheduled-reference graph **resumes at start_clip 2** in the same chain folder `h3_chains/wide_rohit1204_long60`, with verify_resume_history on.
   - It re-renders shots 2–5 with the wide clip and the prompts above.
   - The run took 2704 s for 4 shots (11.3 min per shot) and peaked at 64 °C (`output/…_gpu.csv`, sampled every 15 s).
3. **Grade on the CPU, about 2 min** (t7 `~/face-analysis-venv/bin/python`, with mediapipe 0.10.14, opencv 5.1.0, numpy 2.5.5, and `~/face-analysis-venv/face_landmarker.task`):
   - `python tools/grade_to_shot1.py wide…_wideclip.mp4 wide…_wideclip_graded.mp4 328`: the whole frame is quantile-mapped to shot 1 and smoothed ±1 s.
   - `python tools/grade_face.py wide…_wideclip_graded.mp4 wide…_wideclip_graded2.mp4 328`: the face region is matched to shot 1's face through a feathered ellipse.
   - Both encode with x264 crf 10, preset slow, and copy the audio.

## Reproduce
**Exact, no GPU for shot 1.** On t7 the whole chain folder is kept read-only in `~/anchor-studio/rohit_voice_1128/KEEP_long60_wideclip_2026-12-05/`:
- `chain_wide_rohit1204_long60/` (all checkpoints);
- `inputs/`, `jobs/`, `scripts/`, `output/`.

The steps:
1. Copy `chain_wide_rohit1204_long60/` to `ComfyUI-v038/output/h3_chains/wide_rohit1204_long60/`.
2. Put the 5 input files in `ComfyUI-v038/input/`.
3. `bash wideclip_now.sh`. It pauses and restores the GPU services, and **needs a GPU go**.
4. Run the two grade scripts.

**From scratch:**
1. Run step A with the D1 shot-1 settings.
2. Then run step B.

Expect about 10 min for shot 1 and about 45 min for shots 2–5.

**A one-pass graph is untested.** That would schedule `rohit_speaking6_r4` on scene "1" and the wide clip on scenes "2-5". Verify it against this output before relying on it.

## Not fixed
- The chain still drifts in contrast and shadow (+14 % face contrast by shot 5); only the grade removes it.
- Blinks still run at about 2x real.
- The gaze settles from shot 3 on.
- Lower teeth are still 1.4–1.8x real.
- **The voice is the open problem:** this baseline needs his real voice. The clone has to come close enough to drive the same result.

Measurement tools: `tools/teethsplit.py`, `tools/exprstats.py`, `tools/facetrack.py`. Full notes: `output/RESULTS.md`.
