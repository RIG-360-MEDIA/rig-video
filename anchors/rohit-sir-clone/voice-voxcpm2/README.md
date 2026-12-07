# Rohit Sir clone: THE VOICE, VoxCPM2 (final, 2026-12-07)

**The user, 2026-12-07:** "I liked the voice and everything about it, finalise it."
- A slightly fast pace is accepted. He has said himself that he speaks a little more slowly than he would like.
- **The real test is H3:** the voice must drive H3 to the same result his real voice gives. That is checked at 13 s (D1) and in long form.
- Every other take and the MOSS install were deleted. Only this take and its recipe are kept.

## The recipe
| | |
|---|---|
| Model | VoxCPM2 (OpenBMB, Apache-2.0), weights `openbmb/VoxCPM2@7936080b`; code `voxcpm 2.0.3.post46+g300e4260b`, torch 2.15 (`inputs/packages.txt`) |
| Precision | **fp32**: the same weights, with config `dtype` set to `float32` (`inputs/voxcpm2_config_fp32_used.json`, used through a symlinked model folder) |
| Mode | **Hi-Fi ("ultimate") cloning**: `generate(text, prompt_wav_path=ref, prompt_text=ref_transcript, reference_wav_path=ref, seed=23, normalize=False, denoise=False)`, cfg 2.0, 10 timesteps (defaults), `load_denoiser=False` |
| Reference | `inputs/ref_r1_nuremberg_0806.39.wav`: his Nuremberg talk, 806.39–815.87 s, demucs vocals |
| Reference transcript | `inputs/ref_r1_transcript.txt`: "businessmen, diplomats. People who made individual decisions at individual movements to comply," |
| Seed | **23** |
| Output | 48 kHz mono |

**Notes on the recipe:**
- The transcript has whisper's "movements" where he says "moments". It is kept exactly as used.
- The reference was chosen by `tools/refpick.py`. This clip is his slowest solo-talk clip (3.2 syl/s) with no long pause, a speaker similarity of 0.965, and it lies outside the D1 hold-out.
- **A slower reference gives slower output.** This clip gave VoxCPM2's two longest, most natural-length takes.

**For H3,** `tools/prep_h3audio.py` gives his real-voice files the same treatment:
- the lead silence is cut so speech starts at 0.15 s;
- then D1's `loudnorm=I=-17:TP=-1.5:LRA=20:linear=true`, 24 kHz mono, padded to the chain length (13.67 s for one shot).

## Why this take (`zero_shot_test_RESULTS.md`)
**The test:** 45 takes of the D1 words were scored against his real read with `tools/vmatch.py` and ranked with `tools/rank1207.py`. The models were Chatterbox (voice B's settings), VoxCPM2 in bf16 and fp32, MOSS-TTS v1.5, and MOSS-TTS v1.5 with duration control.

**This take, `voxfp32_r1_s23`, ranked first.**

| Measure | This take | His real read |
|---|---|---|
| Speaker similarity | 0.927 (best take with correct words; Chatterbox best 0.896) | — |
| Length | within 3 % | — |
| Median pitch | 1 st off | — |
| 80 Hz body | within 0.3 dB | — |
| Pitch range | 10.5 st | 13.4 st |
| Articulation | about 0.5 syl/s faster | — |

**Long form:** the same recipe reads the 60 s Nuremberg passage (0:34.30–1:34.95) in 47.8 s, against his 60.6 s. All 104 words are right (`output/vox_long_fp32_r1_s23.wav`).

## H3 test 1: 13 s (D1 with only the voice swapped), 2026-12-07 23:00 IST
**The job is `h3_13s/wide_rohit1207_vox_d1_job.json`.** It is D1's job with only the audio file and run names changed: seed 42, the same prompt, the same references.
- It rendered in 630 s, against D1's 639 s.
- t7's services were paused and restored afterwards.

| Measure | Real (median) | D1 (his real voice) | This voice |
|---|---|---|---|
| Lower teeth area | 0.0137 | 0.0304 | **0.0267** |
| Upper teeth area | 0.0099 | 0.0136 | 0.0136 |
| Mouth open | – | 0.105 | 0.096 |
| Lip-press range | 0.163 | 0.191 | 0.092 |
| **Frown (brow-down) range** | 0.284 | 0.218 | **0.545** |
| Brow raises / min | 0–4.4 | 0 | 4.4 |
| Nods / min | 35.2 | 43.9 | 35.1 |
| Gaze shifts / min | 4.4 | 17.6 | 8.8 |
| Head yaw SD (°) | 0.91 | 2.38 | 2.63 |
| Blinks / min | 17.5 | 22.0 | 26.3 |
| Highest scene score (cuts) | – | 0.014 | 0.014 (no cut) |

- **Same as D1, or closer to real:** teeth, mouth, nods, gaze and head; no cuts.
- **One difference: a frown in the last 4 s.** Brow-down averages 0.39 and then 0.54 over "I'm not saying these countries are Nazi Germany", against D1's 0.27. Up to 10 s the two match. See `h3_13s/face_compare_d1_vs_vox.jpg`: D1 on top, this voice below, at 2, 5, 8, 11, 12.5 and 13.3 s.

## H3 test 2: long form
Scheduled on t7 for 2026-12-08 07:15 IST, as systemd timer `vox-long-0715`. It runs `tools/vox_now.sh long`.
- **Why tomorrow:** the RIG-Video night run uses t7's GPU from 00:00 to 07:00 IST.
- **Procedure:** the baseline `long60-wideclip` procedure. Step A renders scene 1 only on the classic graph. Step B resumes on the wide-clip graph.
- **4 scenes, not 5,** because the voice reads the passage in 47 s. Seeds 42, 52000, 52103, 54206.
- **Prompts:** the baseline templates with only the `<d>` lines changed.
- **Results:** added here when done.

## Kept on t7
- `~/anchor-studio/rohit_voice_1128/KEEP_voice_voxcpm2_2026-12-07/`: the take, the reference, the recipe and the scores.
- `~/rohit_voice_clone/test1207/`: the working folder, with `voxcpm2_fp32_model/` (symlinks plus the fp32 config) and the H3 audio.
- VoxCPM2 itself: `~/tts/venv-voxcpm2` and `~/tts/models/VoxCPM2@7936080b`.
