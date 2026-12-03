# Rohit Sir clone: r6a, the first good option (keep)

r6a is the first render of the Rohit Gandhi anchor clone whose teeth come near the real man's while keeping his identity. It was rendered on trijya-7 on 2026-12-01 at 22:27 IST (16:57 UTC), from the research in `RIG-NEWS-AI-/research_notes/rohit_likeness_2026-11-29/`.

**Do not delete or overwrite this folder.** Later rounds are compared against it. To change the recipe, make a new folder (r7, …) next to it.

## What is in this folder

| File | What it is |
|---|---|
| `r6a_comfy_api_job.json` | The exact ComfyUI API graph that was submitted. Every node and setting is in it. |
| `r6a_prompt.txt` | The shot prompt, extracted from the job: 817 words, the official six-section Ref2VA format. |
| `inputs/picture1_studio_wide_r2.png` | `<Picture 1>`, the studio and framing anchor. In ComfyUI's input folder it is named `studio_wide_r2.png`. |
| `inputs/picture2_face_r3.png` | `<Picture 2>`, his identity: face, hair, glasses, clothes. Input name `face_r3.png`. |
| `inputs/video1_rohit_speaking6_r4.mp4` | `<Video 1>` plus `<Audio 1>`: his real speaking clip, Nuremberg video 14:27.5–14:33.5, 6.04 s, 480x576, de-glared, with his own voice. Input name `rohit_speaking6_r4.mp4`. |
| `inputs/voiceB_master_locked.wav` | The locked voice (voice B, Chatterbox), 13.67 s, 24 kHz mono, −17 LUFS. Input name `rohitB1129_master.wav`. |
| `output/wide_rohit1130_r6a.mp4` | The r6a render: 1280x736, 24 fps, 328 frames, 13.67 s. |
| `tools/render1130.py` | The script that built and ran the job (`python3 render1130.py wide:r6a --pause`). |
| `tools/h3_sparse_override__init__.py` | Our local `h3_sparse_override` ComfyUI node, which is not in any git repo on t7. |
| `tools/teethstat2.py`, `tools/teethsplit.py`, `tools/facetrack.py`, `tools/exprstats.py` | The measurement scripts behind the numbers below (MediaPipe 0.10.14). |

## Settings (16:9, one shot, no chain continuation)

| Node | Setting |
|---|---|
| UNETLoader | `minimax_h3_ref2va_pruned_int8_convrot.safetensors` (20.97 GB) |
| CLIPLoader (type minimax) | `qwen3vl_32b_minimax_h3_int8_convrot.safetensors` (27.14 GB) |
| VAE | `minimax_h3_video_vae_fp16.safetensors`; audio `minimax_h3_audio_vae_fp32.safetensors` (must stay fp32) |
| ModelAttentionBackend | comfy kitchen attention (int8) |
| LoraLoaderModelOnly | `MiniMax-H3-Ref2VA-Acc-8Step_pruned_comfy.safetensors`, strength 1.0 |
| MiniMaxH3SigmaShift | shift_video 12.0, shift_audio 3.0 |
| H3SparseAttentionOverride | tau 1.0, start 0.4, end 1.0, dense_blocks "0-2, 47-49", min_tokens 12288, extra_tokens 256, sink exact_kv_and_rows |
| ApplyMiniMaxH3FirstBlockCache | "H3 Fast — 0.10 / max 2" (threshold 0.1, start 0.1, end 0.95, max hits 2) |
| Sampler | KSamplerSelect **lcm**, BasicScheduler **beta**, 8 steps, denoise 1.0, BasicGuider (CFG 1; the weights are guidance-distilled) |
| Seed / size | seed **42**, 1280x736, length 328 frames at 24 fps |
| MiniMaxH3ReferenceToVideo | ref_image_size "match"; ref_image_0 = Picture 1, ref_image_1 = Picture 2, ref_video_0 = Video 1, ref_video_audio_0 = the clip's own audio |
| MiniMaxH3ChainPolicy | lock_source_audio **true**, final_audio source, generated_continuity off, incoming_transition cut, source_reference off |
| MiniMaxH3ChainPlan | anchor_mode head, audio_mode generated_audio, continuation_mode audio_feathered_av, context 39 / audio_context 39, encode_mode video, crop disabled |
| Source audio | LoadAudio `rohitB1129_master.wav` → MiniMaxH3SourceTimeline |

**Software on trijya-7:**
- ComfyUI `ComfyUI-v038` at 20ca544ee (v0.38.1), torch 2.13.0+cu130.
- ComfyUI-MiniMaxH3-Context-Loop 0.5.11 (93d6bf1).
- ComfyUI-MiniMaxH3-FirstBlockCache 1.1.0 (f7a2712).
- GPU: RTX 4090, 24 GB, capped at 250 W. The render took 630 s.

**Memory limit:**
- Use the **6 s** clip.
- The 8.1 s clip (`rohit_speaking8_r2.mp4`) makes the sequence about 112k tokens. That is at the 24 GB edge, and it ran out of memory on 2026-12-01.
- The 6 s clip gives about 101k tokens and fits.
- Start only when the GPU is free.

## The prompt (what makes r6a work)

The prompt uses the official H3 reference-mode format from MiniMax-H3 `skills/h3-prompt-writing/references/ref-en.txt`:
- **`subject_definitions`:** `<Subject 1>` takes his look from `<Picture 2>` and his mouth movements from `<Video 1>`. `<Picture 1>` is the composition anchor. `<Audio 1>` is referenced only for how his mouth shapes each sound.
- **`summary`:** tagged `[reference generation + audio reference]`.
- **`retention_analysis`:**
  - Picture 1: fully_preserved.
  - Subject 1: partially_preserved (only mouth movement taken from the clip).
  - Video 1: weak_reference.
  - Audio 1: reference.
- **`detailed_description`:** 446 words.
  - The mouth is described positively only: small rounded openings, upper lip low over the upper teeth, mostly the dark of the mouth showing.
  - Three or four blinks.
  - The two dialogue sentences sit in `<d>[English]…</d>`, with expression beats between them.
  - No "never" lines.
- **`overall_soundscape`** and **`non_diegetic_music`:** unchanged from earlier rounds.

## Results (same measures for every run; mouth-width-normalised)

| Measure | Real man | **r6a** | r5a (photo only) | r4a (old clip run) |
|---|---|---|---|---|
| Teeth area | 0.024 | **0.045** (best so far) | 0.067 | 0.047 |
| Teeth brightness above skin | +12 | **+21** | +40 | +21 |
| Mouth opening | 0.069 | **0.100** | 0.112 | 0.099 |
| Upper teeth area | 0.010 | **0.015** (close) | 0.027 | 0.016 |
| Lower teeth area | 0.014 | **0.030** (2.2x, still wrong) | 0.040 | 0.031 |
| Cuts | 0 | 0 | 0 | 0 |

## Known faults (what the next rounds work on)

1. **The lower teeth are still too visible.**
   - The jaw opens about 30% more than his.
   - His lips round much less (pucker 0.08 against his 0.23).
   - The lower lip doesn't ride up over the lower teeth.
   - This is not caused by the clip, face size, loudness or the prompt.
   - The test plan is in `research_notes/rohit_likeness_2026-11-29/LOWER_LIP_INVESTIGATION.md`:
     - **D1** (his real voice, prepared) runs first;
     - then the model settings: pytorch (bf16) attention instead of int8, euler instead of lcm, sparse attention off, no speed LoRA at 30 steps.
   - Post-render lip lifting was rejected by the user: the render itself must be right.
2. **A frown and a green lens glare come over from the clip.** H3 copies the clip's whole face whatever the prompt says. A cleaner clip (relaxed brow, no glare) is the lever.
3. **His brows never lift** (0 brow raises a minute, against 4.4 in r5a).

## Running it again (trijya-7)

1. The ComfyUI input folder needs the four inputs under their input names (see the table above).
2. Run:
   ```bash
   cd ~/anchor-studio/rohit_voice_1128
   python3 render1130.py wide:r6a --pause
   ```
3. `--pause` pauses ROBIN's Ollama, the Pranav-Tools worker and Collect's model server, and restores them afterwards. A backup restore timer runs for 75 min.
4. Since 2026-12-02 the script kills only our own ComfyUI on :8199 and leaves rig-grow's servers alone.
5. vo-vision stays off.
