# Same-text clone test, 2026-12-07 (t7 4090, free memory only, nothing paused)

## The test
- **Text:** the D1 words (42 syllables, 27 words).
- **Judged against:** his real read, `rohit_real_d1.wav` (13.72 s).
- **References:** 3 solo-talk clips picked by `refpick.py`, all outside the 739.6–772.5 s hold-out.

| Ref | Clip | Length | Articulation (syl/s) | Speaker similarity |
|---|---|---|---|---|
| r1 | nuremberg_0806.39 | 9.5 s | 3.2 | 0.965 |
| r2 | nuremberg_0772.91 | 6.2 s | 4.4 | 0.951 |
| r3 | nuremberg_0699.53 | 9.1 s | 3.9 | 0.962 |

- **Seeds:** 11, 23, 41.
- **Models and settings:**
  - Chatterbox: original English, voice B's settings (exaggeration 0.3, cfg 0.3).
  - VoxCPM2: Hi-Fi mode (reference + its transcript), in bf16 and in fp32.
  - MOSS-TTS v1.5: plain reference cloning.
  - MOSS-TTS v1.5 + duration control: tokens = 170, worked out from his average speaking rate of 3.08 syl/s. That predicts 13.62 s; his real read is 13.72 s.
- **Total:** 45 takes.

**Run times and peak GPU memory (each ran only when that much memory was free):**

| Model | Time | Peak memory |
|---|---|---|
| Chatterbox | 2 min | 3.7 GB |
| VoxCPM2 bf16 | 2 min | 5.8 GB |
| VoxCPM2 fp32 | 2.5 min | 10.8 GB |
| MOSS (both variants) | 21 min | 23.3 GB |

## Results (`rank1207.py`: mean rank over 9 measures, after a words check; `ranking.json`)

**Per model:**

| Model | Takes with the right words | Speaker similarity, mean / best | Length off (median) | Articulation off (median) | Pause share off (median) |
|---|---|---|---|---|---|
| Chatterbox | 5/9 | 0.878 / 0.896 | 29 % short | +1.48 syl/s | 9.6 pts |
| VoxCPM2 bf16 | 8/9 | 0.901 / 0.919 | 26 % | +1.02 | 6.5 |
| VoxCPM2 fp32 | 9/9 | 0.895 / **0.927** | 24 % | +1.13 | 9.2 |
| MOSS | 6/9, plus 1 runaway (79 s) | 0.899 / 0.949* | 19 % | +0.99 | 14.4 |
| MOSS + duration | 6/9, plus 1 garbled | 0.891 / 0.915 | 14 % | +1.19 | 17.6 |

\* The 0.949 take has 2 words wrong, a 2.9 s pause and 43 % extra length.

**The real read is the reference point** for these measures: articulation 3.63 syl/s, median pitch 82.8 Hz, pitch range 13.4 st, 80 Hz body +18.0 dB, pauses 14.4 % of the time.

**Overall ranking:**
- 4 of the top 6 takes are VoxCPM2, and 2 are MOSS.
- Chatterbox's best take ranks 15th.

**The best take is `voxfp32_r1_s23`:**
- speaker similarity 0.927, the highest of any take with the right words;
- length within 3 % of his;
- median pitch 1 st off;
- 80 Hz body 0.3 dB off.
- **Still wrong:** the pitch range is 2.8 st too narrow, it pauses more than he does, and word lengths follow his only loosely (correlation 0.30).

**The reference sets the pace for VoxCPM2.** The slow r1 clip gave its two longest takes: 0.97 and 0.96 of his length.

**MOSS duration control hits the length but not the pace.**
- Every take came out exactly 13.68 s.
- But it still speaks fast (+1.2 syl/s) and fills the time with silence: pauses take 18 points more of the time than in his read, with the longest up to 2.3 s.
- For lip-sync this is worse, not better.

**MOSS is also unreliable at this size:**
- Plain takes ran 11.0–21.5 s, plus one runaway at 79 s.
- It needs 23.3 GB, the whole 4090.

**Every model still talks faster than him** (articulation +0.5 to +2 syl/s). None reached his pace from zero-shot cloning alone.

## Listen (`listen/`, all brought to -17 LUFS, nothing else changed)
- 01: his real read.
- 02: the VoxCPM2 best take (fp32 r1 s23).
- 03: the VoxCPM2 runner-up (fp32 r2 s11, best pitch-contour match 0.86).
- 04: the MOSS best take (r1 s41).
- 05: the Chatterbox best take, with voice B's settings (r2 s41).

## Notes
- **Voice B's existing file (`master_B_1129.wav`) reads a different sentence,** so it is left out of the same-text ranking. The Chatterbox takes made with voice B's exact settings stand in for it.
- **`vmatch.py` fix:** faster-whisper couldn't open file paths with the installed PyAV, so audio is now decoded with librosa (the same way `vanalyze.py` already does it).
- **MOSS environment:** `~/tts/venv-moss`, code at OpenMOSS/MOSS-TTS 6d24d68, weights in `~/tts/models/MOSS-TTS-v1.5` and `MOSS-Audio-Tokenizer`.
