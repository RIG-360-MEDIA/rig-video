"""Second pass after grade_to_shot1.py: match the FACE region back to shot 1's face (2026-12-05).
The whole-frame grade fixes the studio but not the face (a small part of the frame), where the chain drift shows as darker
shadows. Per frame: MediaPipe face box (smoothed +-0.5 s, padded 35 %), per-channel 41 quantiles of the face pixels, smoothed
+-1 s; target = median shot-1 face quantiles; quantile-mapping LUT applied through a feathered elliptical mask (no hard edge).
usage: grade_face.py in.mp4 out.mp4 [ref_end_frame=328]"""
import sys, subprocess, json, numpy as np, cv2
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions

src, dst = sys.argv[1], sys.argv[2]; ref_end = int(sys.argv[3]) if len(sys.argv) > 3 else 328
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                  "-of", "json", src], capture_output=True, text=True).stdout)["streams"][0]
W, H = info["width"], info["height"]; Q = np.linspace(0.005, 0.995, 41)
det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path="/home/trijya-7/face-analysis-venv/face_landmarker.task")))

def frames():
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    while True:
        b = p.stdout.read(W * H * 3)
        if len(b) < W * H * 3: break
        yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    p.wait()

def smooth(a, k):
    pad = np.pad(a, [(k // 2, k // 2)] + [(0, 0)] * (a.ndim - 1), mode="edge")
    return np.stack([pad[i:i + k].mean(0) for i in range(len(a))])

boxes, last = [], None
for f in frames():
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=f.copy()))
    if r.face_landmarks:
        lm = np.array([[p.x * W, p.y * H] for p in r.face_landmarks[0]]); last = [*lm.min(0), *lm.max(0)]
    boxes.append(last)
boxes = np.array([b if b is not None else next(x for x in boxes if x is not None) for b in boxes], float)
boxes = smooth(boxes, 13)                                                                     # +-0.25 s
qs = []
for f, (x0, y0, x1, y1) in zip(frames(), boxes):
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0), (y1 - y0)
    face = f[int(y0):int(y1), int(x0):int(x1)]
    qs.append([np.quantile(face[..., c], Q) for c in range(3)])
qs = np.array(qs); ref = np.median(qs[:ref_end], axis=0); sm = smooth(qs, 49)
x = np.arange(256)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "24", "-i", "-",
                        "-i", src, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "10", "-preset", "slow", "-pix_fmt", "yuv420p",
                        "-c:a", "copy", dst], stdin=subprocess.PIPE)
for i, (f, (x0, y0, x1, y1)) in enumerate(zip(frames(), boxes)):
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 1.35, (y1 - y0) * 1.35
    mask = np.zeros((H, W), np.float32)
    cv2.ellipse(mask, (int(cx), int(cy)), (int(w / 2), int(h / 2)), 0, 0, 360, 1.0, -1)
    mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=w * 0.12)[..., None]
    g = np.empty_like(f)
    for c in range(3):
        s = np.maximum.accumulate(sm[i, c] + np.arange(41) * 1e-4)
        lut = np.interp(x, s, ref[c]); lo, hi = s[0], s[-1]
        lut[x < lo] = x[x < lo] + (ref[c][0] - lo); lut[x > hi] = x[x > hi] + (ref[c][-1] - hi)
        g[..., c] = cv2.LUT(f[..., c], np.clip(lut, 0, 255).round().astype(np.uint8))
    out = (f * (1 - mask) + g * mask).round().astype(np.uint8)
    enc.stdin.write(out.tobytes())
enc.stdin.close(); enc.wait(); print("face-graded ->", dst)
