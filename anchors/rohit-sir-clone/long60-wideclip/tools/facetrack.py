"""Per-frame MediaPipe blendshapes + head pose. usage: facetrack.py video.mp4 out.json [crop x,y,w,h]"""
import sys, json, math, cv2, numpy as np, mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
src, out = sys.argv[1], sys.argv[2]
crop = [int(v) for v in sys.argv[3].split(",")] if len(sys.argv) > 3 else None
lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path="/home/trijya-7/face-analysis-venv/face_landmarker.task"),
    running_mode=vision.RunningMode.VIDEO, output_face_blendshapes=True, output_facial_transformation_matrixes=True, num_faces=1))
cap = cv2.VideoCapture(src); fps = cap.get(cv2.CAP_PROP_FPS); rows = []; i = 0
while True:
    ok, fr = cap.read()
    if not ok: break
    if crop: x, y, w, h = crop; fr = fr[y:y + h, x:x + w]
    s = 512 / max(fr.shape[:2]); fr = cv2.resize(fr, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC) if s > 1 else fr
    r = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)), int(i * 1000 / fps))
    if r.face_blendshapes:
        b = {c.category_name: round(c.score, 4) for c in r.face_blendshapes[0]}
        M = np.array(r.facial_transformation_matrixes[0])[:3, :3]
        b["pitch"] = round(math.degrees(math.atan2(M[2, 1], M[2, 2])), 2)
        b["yaw"] = round(math.degrees(math.asin(-M[2, 0])), 2)
        b["roll"] = round(math.degrees(math.atan2(M[1, 0], M[0, 0])), 2)
        b["t"] = round(i / fps, 3); rows.append(b)
    i += 1
json.dump({"fps": fps, "frames": i, "rows": rows}, open(out, "w"))
print(src, "frames", i, "faces", len(rows))
