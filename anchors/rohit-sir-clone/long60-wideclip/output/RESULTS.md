# 60 s long-form test: D1 recipe over his real voice (2026-12-04 23:33 → 2026-12-05 00:29 IST)

**Setup:** `long1204.py` / `long_now.sh` on t7. Nuremberg 0:34.30–1:34.95 is his real voice, locked, with D1's loudnorm.
- **Shots:** 5 chained shots of 328 frames. Shot 1 is D1 exactly (seed 42). Shots 2–5 use the soft_av join (a 39-frame prefix) and seeds 52000 / 52103 / 54206 / 52103.
- **References:** the studio picture, face picture and 6 s clip are on every shot.
- **Run:** 3314 s for 61.83 s of video (1484 frames). Services were restored afterwards.

## Result
- **Joins:** seamless. The scene score at every join is ≤ 0.009.
- **Two unwanted hard cuts inside shots:**
  - At 14.875 s (score 0.41), 1.2 s into shot 2, it cuts to a **close-up**. Shot 3 inherits the close-up through the prefix.
  - At 38.75 s (0.375), 1.0 s into shot 4, it cuts back to a wide. The new wide is framed a little closer than shot 1.
  - **Likely cause: the prompt.** Each shot still says "a medium static shot framed as in <Picture 1>" but nowhere says "one continuous take, no cuts". Shot 4's cut is the prompt pulling the close-up back to Picture 1's framing. The main pipeline's continuation prompt opens with "Static Shot. The camera stays locked…", which ours lacks.
- **Colour:** stable within shots 1 and 4–5, but the wide after the cut-back is 8 % brighter, less blue and slightly more contrasty than shot 1 (background RGB 32/29/77 → 35/33/71).

## Face per shot (real median / D1 / s1 … s5)
| | real | D1 | s1 | s2 | s3 | s4 | s5 |
|---|---|---|---|---|---|---|---|
| lower teeth | 0.0137 | 0.0304 | **0.0229** | 0.0211 | 0.0294 | 0.0280 | 0.0246 |
| upper teeth | 0.0099 | 0.0136 | 0.0102 | 0.0146 | 0.0167 | 0.0134 | 0.0128 |
| frown range | 0.284 | 0.218 | 0.234 | 0.251 | 0.262 | 0.310 | 0.387 |
| lip-press range | 0.163 | 0.191 | 0.141 | 0.323 | 0.417 | 0.236 | 0.233 |
| head yaw SD (°) | 0.91 | 2.38 | 2.49 | 2.50 | 1.30 | 0.99 | 0.75 |
| head roll SD (°) | 1.30 | 2.48 | 1.78 | 2.40 | 1.79 | 2.09 | 2.11 |
| blinks / min | 17.5 | 22.0 | 39.4 | 39.6 | 34.8 | 34.8 | 29.9 |
| gaze shifts / min | 4.4 | 17.6 | 13.1 | 4.9 | 0 | 0 | 0 |

- **Teeth:** hold up, and are lower than D1 in every shot (best 0.021–0.023).
- **Head:** calms down over the minute, ending close to real (yaw 0.75–0.99).
- **Drifting:** the frown range grows (0.23 → 0.39); lip-press is high in the close-up shots; blinking is about 2x real all the way; the gaze stops moving from shot 3 on.
- **Not measured:** lip-sync across the joins. It needs a watch.

## Next (needs a go)
Same job with one change: every shot gets an explicit continuous-take line, e.g. "One continuous take: the camera holds exactly this medium framing for the whole shot, with no cut, no close-up and no change of shot size." Also cut the blink count to "two or three". About 55 min on t7.

## 2026-12-05 follow-ups (refs1 → refs1b → refsall → wideclip)
| Run | Shots 2–5 get | Framing text | Cuts | Face contrast s1→s5 | Dark % s1→s5 | Lower / upper teeth | min per new shot |
|---|---|---|---|---|---|---|---|
| refs1 | nothing | medium (wrong) | close-up at the first join | – | – | – | 7.7 |
| refs1b (A-b) | nothing | real wide | none | 40.1 → 47.0 | 3.9 → 6.4 | – | 7.7 |
| refsall | both pictures + close clip | real wide | close-up 1.2 s into shot 2 (stopped after shot 3) | – | – | – | 10.5 |
| **wideclip** | both pictures + **wide** clip (768x432) | real wide | **none** | 40.1 → 45.8 | 3.9 → 6.1 | **0.019–0.024 / 0.008–0.010** (real 0.014 / 0.010; D1 0.030 / 0.014) | 11.3 |

- **The close-up cuts came from the close (chest-up) speaking clip** on continuation shots. The wide clip, from the same moment uncropped, removes them.
- **Teeth in wideclip are the best of any render so far**, in every shot.
- **The face still gets more contrast and shadow along the chain,** only a little less than with no references (+14 % vs +17 %).
  - My earlier reading of run 1 ("references keep the face clean") was confounded. Its wide shots 4–5 came right after a hard cut back to the wide, which re-established the picture fresh. The references themselves don't stop the build-up.
  - It is the chain's own carry-over, consistent with Motion Context showing the same.
