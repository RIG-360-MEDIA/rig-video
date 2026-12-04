"""Teeth visibility anchored on lip landmarks. usage: teethstat.py video [every_n]
teeth px = inside the inner-lip polygon, bright (L>=0.62 of max) and low-chroma; heights normalised by mouth width."""
import sys, cv2, numpy as np, mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path="/home/trijya-7/face-analysis-venv/face_landmarker.task"),
    running_mode=vision.RunningMode.IMAGE, num_faces=1))
INNER = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]
cap = cv2.VideoCapture(sys.argv[1]); n = int(sys.argv[2]) if len(sys.argv) > 2 else 2; i = 0
W, H = cap.get(3), cap.get(4); A, TH, OPEN, LT, BT, SK, DK, FL = [], [], [], [], [], [], [], []
while True:
    ok, fr = cap.read()
    if not ok: break
    i += 1
    if i % n: continue
    r = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)))
    if not r.face_landmarks: continue
    p = np.array([[q.x * W, q.y * H] for q in r.face_landmarks[0]])
    mw = np.linalg.norm(p[61] - p[291])
    s = 160.0 / mw                                  # resample mouth to a fixed 160 px width
    x0, y0 = p[[61, 291, 0, 17]].min(0) - 0.3 * mw; x1, y1 = p[[61, 291, 0, 17]].max(0) + 0.3 * mw
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    crop = cv2.resize(fr[y0:int(y1), x0:int(x1)], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    poly = ((p[INNER] - [x0, y0]) * s).astype(np.int32)
    mask = np.zeros(crop.shape[:2], np.uint8); cv2.fillPoly(mask, [poly], 1)
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(float)
    L, a, b = lab[..., 0], lab[..., 1] - 128, lab[..., 2] - 128
    chroma = np.hypot(a, b)
    # skin reference: band below the lower lip
    skin = lab[min(crop.shape[0] - 1, int((p[17, 1] - y0) * s) + 2): min(crop.shape[0], int((p[17, 1] - y0) * s) + 12), int(40):int(120)]
    skinL = np.median(skin[..., 0]) if skin.size else np.nan
    inner = mask == 1
    teeth = inner & (L > skinL - 5)                  # anything in the opening as bright as skin or brighter = teeth
    dark = inner & (L < skinL - 45)                  # mouth cavity / tongue shadow
    DK.append(dark.sum() / max(1, inner.sum())); FL.append(teeth.sum() / max(1, inner.sum()))
    OPEN.append(mask.sum() / 160.0 ** 2)
    A.append(teeth.sum() / 160.0 ** 2)
    cols = teeth[:, 60:100].sum(0)                    # vertical teeth extent at the mouth centre
    TH.append(np.mean(cols) / 160.0)
    if teeth.sum() > 20: LT.append(L[teeth].mean()); BT.append(b[teeth].mean())
    SK.append(skinL)
A, TH, OPEN = map(np.array, (A, TH, OPEN))
print("%-24s n %4d | opening %.3f | teeth area %.4f | teeth height/mouthW %.3f (p90 %.3f) | opening filled by teeth %2.0f%% | dark cavity %2.0f%% | teeth L-skin %+.0f b* %.1f" % (
    sys.argv[1].split("/")[-1].replace("wide_rohit1130_",""), len(A), OPEN.mean(), A.mean(), TH.mean(), np.percentile(TH, 90),
    100 * np.mean(FL), 100 * np.mean(DK), (np.mean(LT) if LT else 0) - np.nanmedian(SK), np.mean(BT) if BT else 0))
