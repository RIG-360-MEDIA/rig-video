# Rohit Sir clone: D1, the BASELINE TO ACHIEVE (2026-12-04)

**The user, 2026-12-04:** D1 is the best render so far, better than anything else in movement, motion and teeth. It is the target every later round is judged against. It replaces r6a as the reference (r6a stays saved in `../r6a/`).

D1 is r6f (r6a's recipe with the whole read in one `<d>` line) **driven by Rohit Sir's real voice** instead of the cloned voice B. So D1 can't be reproduced for a new script yet: the next job is a voice clone close enough to this real audio that the renders match D1.

## Rendered
t7 (RTX 4090, 250 W cap), ComfyUI-v038 :8199, 2026-12-04 20:01–20:11 IST, 639 s, peak 64 °C. Launcher `tools/d1_now.sh`, command `FFN_CHUNKS=4 python3 render1130.py wide:d1 --pause`.

## The recipe (everything is in `d1_comfy_api_job.json`)
- **Model:** H3 Ref2VA `minimax_h3_ref2va_pruned_int8_convrot.safetensors` + LoRA `MiniMax-H3-Ref2VA-Acc-8Step_pruned_comfy.safetensors` 1.0. Text encoder `qwen3vl_32b_minimax_h3_int8_convrot`, video VAE fp16, audio VAE fp32.
- **Sampling:** lcm / beta, 8 steps, **seed 42** (plan `shots[0].seed`), shift 12/3.
- **Speed settings:** sparse attention override 0.4–1.0 (`tools/h3_sparse_override__init__.py`), First Block Cache "H3 Fast 0.10 / max 2", comfy-kitchen int8 attention, **`MiniMaxChunkFeedForward` chunks 4, seq_threshold 4096** (exact; added because the first D1 ran out of memory at 107,827 tokens).
- **Size:** 1280x736, 328 frames at 24 fps (13.67 s). Contex-Loop chain, `audio_feathered_av`, lock_source_audio.
- **Prompt:** `d1_prompt.txt`, 810 words, official six-section format, **one `<d>` line**: "These are not commentators. These are researchers. People who spent their careers studying how free societies lose their freedom. I'm not saying these countries are Nazi Germany."
- **Inputs** (`inputs/`):
  - `<Picture 1>` `picture1_studio_wide_r2.png` (ComfyUI name `studio_wide_r2.png`)
  - `<Picture 2>` `picture2_face_r3.png` (`face_r3.png`)
  - `<Video 1>` `video1_rohit_speaking6_r4.mp4` (`rohit_speaking6_r4.mp4`, the 6 s clip)
  - `<Audio>` `audio1_rohit_real_voice_d1.wav` (`rohit_real_d1.wav`): his real voice, Nuremberg talk 12:31.5–12:45.17, loudness-matched to voice B. Not overlapping the 14:27.5 clip.

## Measured (vs the real Nuremberg video, 31 windows of 13.67 s)
| | real (median) | r6f (voice B) | **D1** |
|---|---|---|---|
| lower teeth area | 0.0137 | 0.0308 | 0.0304 |
| upper teeth area | 0.0099 | 0.0141 | 0.0136 |
| frown (brow-down) range | 0.284 | 0.539 | **0.218** |
| lip-press range | 0.163 | 0.373 | **0.191** |
| head yaw SD (°) | 0.91 | 1.90 | 2.38 |
| head roll SD (°) | 1.30 | 1.47 | 2.48 |
| gaze shifts / min | 4.4 | 0 | 17.6 |
| cut at 5.6 s (scene score) | – | 0.016 (jump) | 0.0009 (none) |

The numbers say the teeth and head are still off real, but by the user's eye D1 is the best overall. The voice is what moved the frown, lip-press and the cut.

## Reproduce
On t7, in `~/anchor-studio/rohit_voice_1128/`, with `render1130.py` from `tools/`: `bash d1_now.sh` (pauses mesh-llm, Collect video worker, robin, Pranav, Collect Ollama, vo-vision; restores them after). Needs a GPU go. A read-only copy lives on t7 in `~/anchor-studio/rohit_voice_1128/KEEP_d1_2026-12-04/`.
