"""Grade a chained H3 video back to its first shot's look (2026-12-05). CPU only; the input file is never changed.
The chain drift is slow and steady (face contrast 40 -> 46, dark pixels 3.9 -> 6.1 %, background blue 106 -> 100 over 60 s), so:
  1. per frame, per RGB channel: 41 quantiles (0.5 %..99.5 %) on every 4th pixel;
  2. the target = the median quantiles of shot 1 (frames 0..ref_end);
  3. each frame's quantiles are smoothed over +-1 s, so mouth/blink changes never drive the grade (no flicker) and there is
     no step at the joins;
  4. a per-channel lookup table maps the smoothed quantiles onto the target (quantile mapping), applied to the full frame.
Audio is copied untouched. usage: grade_to_shot1.py in.mp4 out.mp4 [ref_end_frame=328]"""
import sys, subprocess, json, numpy as np, cv2

src, dst = sys.argv[1], sys.argv[2]; ref_end = int(sys.argv[3]) if len(sys.argv) > 3 else 328
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,nb_frames",
                                  "-of", "json", src], capture_output=True, text=True).stdout)["streams"][0]
W, H, N = info["width"], info["height"], int(info["nb_frames"])
Q = np.linspace(0.005, 0.995, 41)

def frames():
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    while True:
        b = p.stdout.read(W * H * 3)
        if len(b) < W * H * 3: break
        yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    p.wait()

qs = np.array([[np.quantile(f[::4, ::4, c], Q) for c in range(3)] for f in frames()])        # [N, 3, 41]
ref = np.median(qs[:ref_end], axis=0)
k = 49; pad = np.pad(qs, ((k // 2, k // 2), (0, 0), (0, 0)), mode="edge")
sm = np.stack([pad[i:i + k].mean(0) for i in range(len(qs))])                               # +-1 s moving average
x = np.arange(256)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "24", "-i", "-",
                        "-i", src, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "10", "-preset", "slow", "-pix_fmt", "yuv420p",
                        "-c:a", "copy", dst], stdin=subprocess.PIPE)
shift = []
for i, f in enumerate(frames()):
    out = np.empty_like(f)
    for c in range(3):
        s = np.maximum.accumulate(sm[i, c] + np.arange(41) * 1e-4)                         # strictly increasing for interp
        lut = np.interp(x, s, ref[c], left=None, right=None)
        lo, hi = s[0], s[-1]                                                                # outside the 0.5-99.5 % range: same offset
        lut[x < lo] = x[x < lo] + (ref[c][0] - lo); lut[x > hi] = x[x > hi] + (ref[c][-1] - hi)
        out[..., c] = cv2.LUT(f[..., c], np.clip(lut, 0, 255).round().astype(np.uint8))
    shift.append(float(np.abs(out.astype(int) - f).mean()))
    enc.stdin.write(out.tobytes())
enc.stdin.close(); enc.wait()
print(f"graded {N} frames -> {dst}; mean |change| per pixel: shot1 {np.mean(shift[:ref_end]):.2f}, last 12 s {np.mean(shift[-288:]):.2f}")
