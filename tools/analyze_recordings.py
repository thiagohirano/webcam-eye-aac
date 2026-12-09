from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

LEFT_EYE_OUTER = 33
LEFT_EYE_INNER = 133
LEFT_EYE_TOP = 159
LEFT_EYE_BOTTOM = 145
LEFT_IRIS = (468, 469, 470, 471, 472)

RIGHT_EYE_INNER = 362
RIGHT_EYE_OUTER = 263
RIGHT_EYE_TOP = 386
RIGHT_EYE_BOTTOM = 374
RIGHT_IRIS = (473, 474, 475, 476, 477)

EYE_BLENDSHAPES = [
    "eyeLookOutLeft",
    "eyeLookInLeft",
    "eyeLookOutRight",
    "eyeLookInRight",
    "eyeLookUpLeft",
    "eyeLookUpRight",
    "eyeLookDownLeft",
    "eyeLookDownRight",
    "eyeBlinkLeft",
    "eyeBlinkRight",
    "eyeWideLeft",
    "eyeWideRight",
    "eyeSquintLeft",
    "eyeSquintRight",
]


def analyze_video(video_path: Path, meta_path: Path, model_path: Path, downscale_w: int = 0) -> None:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    frames_meta = meta["frames"]

    base_options = mp_python.BaseOptions(model_asset_path=str(model_path))
    options = vision.FaceLandmarkerOptions(
        base_options=base_options,
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        min_face_detection_confidence=0.35,
        min_face_presence_confidence=0.35,
        min_tracking_confidence=0.35,
        output_face_blendshapes=True,
    )
    landmarker = vision.FaceLandmarker.create_from_options(options)

    cap = cv2.VideoCapture(str(video_path))
    total = 0
    detected = 0
    brightness_list = []
    eye_px_widths = []

    by_label: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        if idx >= len(frames_meta):
            break
        fm = frames_meta[idx]
        idx += 1
        total += 1

        if downscale_w > 0 and frame.shape[1] > downscale_w:
            sc = downscale_w / frame.shape[1]
            frame = cv2.resize(frame, (downscale_w, int(round(frame.shape[0] * sc))), interpolation=cv2.INTER_AREA)

        h, w = frame.shape[:2]
        gray_mean = float(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).mean())
        brightness_list.append(gray_mean)

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts_ms = int(fm["t"] * 1000) + 1
        res = landmarker.detect_for_video(mp_img, ts_ms)

        if not res.face_landmarks:
            continue
        detected += 1

        # Skip initial 0.9s transition settle for clean steady-state statistics
        if fm["step_elapsed"] < 0.9:
            continue

        lm = res.face_landmarks[0]
        bs = {b.category_name: b.score for b in res.face_blendshapes[0]} if res.face_blendshapes else {}
        label = fm["label"]

        l_out, l_in = lm[LEFT_EYE_OUTER], lm[LEFT_EYE_INNER]
        l_top, l_bot = lm[LEFT_EYE_TOP], lm[LEFT_EYE_BOTTOM]
        l_ix = sum(lm[i].x for i in LEFT_IRIS) / len(LEFT_IRIS)
        l_iy = sum(lm[i].y for i in LEFT_IRIS) / len(LEFT_IRIS)

        r_in, r_out = lm[RIGHT_EYE_INNER], lm[RIGHT_EYE_OUTER]
        r_top, r_bot = lm[RIGHT_EYE_TOP], lm[RIGHT_EYE_BOTTOM]
        r_ix = sum(lm[i].x for i in RIGHT_IRIS) / len(RIGHT_IRIS)
        r_iy = sum(lm[i].y for i in RIGHT_IRIS) / len(RIGHT_IRIS)

        l_w = max(abs(l_in.x - l_out.x), 1e-4)
        r_w = max(abs(r_out.x - r_in.x), 1e-4)
        eye_px_widths.append(((l_w + r_w) * 0.5) * w)

        l_rx = ((l_ix - min(l_out.x, l_in.x)) / l_w - 0.5) * 2.0
        r_rx = ((r_ix - min(r_in.x, r_out.x)) / r_w - 0.5) * 2.0
        geo_x = (l_rx + r_rx) * 0.5

        # Vertical iris vs eye corners midpoint
        l_mid_y = (l_out.y + l_in.y) * 0.5
        r_mid_y = (r_in.y + r_out.y) * 0.5
        geo_y_corners = (((l_iy - l_mid_y) / l_w) + ((r_iy - r_mid_y) / r_w)) * 1.5

        # Vertical iris vs eyelid top/bottom
        l_h = max(abs(l_bot.y - l_top.y), 1e-4)
        r_h = max(abs(r_bot.y - r_top.y), 1e-4)
        geo_y_lids = (((l_iy - l_top.y) / l_h - 0.5) + ((r_iy - r_top.y) / r_h - 0.5))

        ear = ((l_h / l_w) + (r_h / r_w)) * 0.5

        bucket = by_label[label]
        bucket["geo_x"].append(geo_x)
        bucket["geo_y_corners"].append(geo_y_corners)
        bucket["geo_y_lids"].append(geo_y_lids)
        bucket["ear"].append(ear)
        for name in EYE_BLENDSHAPES:
            bucket[name].append(bs.get(name, 0.0))

    cap.release()
    landmarker.close()

    print(f"\n==================== {video_path.name} (width={downscale_w or 'native 1280'}) ====================")
    print(
        f"Frames: {total} | Face detected: {detected} ({100*detected/max(total,1):.1f}%) "
        f"| Mean brightness: {np.mean(brightness_list):.1f} "
        f"| Mean eye width: {np.mean(eye_px_widths):.1f}px"
    )

    labels_order = ["center", "left", "right", "up", "down", "blink"]
    features = [
        "geo_x",
        "eyeLookOutLeft",
        "eyeLookInRight",
        "eyeLookOutRight",
        "eyeLookInLeft",
        "geo_y_corners",
        "geo_y_lids",
        "eyeLookUpLeft",
        "eyeLookUpRight",
        "eyeLookDownLeft",
        "eyeLookDownRight",
        "ear",
        "eyeBlinkLeft",
        "eyeBlinkRight",
    ]
    header = f"{'feature':<18}" + "".join(f"{lb:>14}" for lb in labels_order)
    print(header)
    print("-" * len(header))
    for feat in features:
        row = f"{feat:<18}"
        for lb in labels_order:
            vals = by_label[lb].get(feat, [])
            if vals:
                row += f"{np.median(vals):>8.3f}±{np.std(vals):.2f}"
            else:
                row += f"{'---':>14}"
        print(row)

    # Check Cohen's d separation for candidate composite signals
    def cohen_d(a, b) -> float:
        if len(a) == 0 or len(b) == 0:
            return 0.0
        ma, mb = np.mean(a), np.mean(b)
        sa, sb = np.std(a), np.std(b)
        pooled = np.sqrt((sa * sa + sb * sb) * 0.5) + 1e-6
        return float((ma - mb) / pooled)

    print("\n--- Signal Separability (Cohen's d, higher |d| = MUCH cleaner!) ---")
    # Compute candidate composites per label
    for mode_name, fn in [
        ("geo_x ONLY", lambda b: np.array(b["geo_x"])),
        (
            "bs_x (OutL+InR)-(OutR+InL)",
            lambda b: 0.5 * (np.array(b["eyeLookOutLeft"]) + np.array(b["eyeLookInRight"]))
            - 0.5 * (np.array(b["eyeLookOutRight"]) + np.array(b["eyeLookInLeft"])),
        ),
        (
            "bs_up (UpL+UpR)/2",
            lambda b: 0.5 * (np.array(b["eyeLookUpLeft"]) + np.array(b["eyeLookUpRight"])),
        ),
        (
            "bs_down (DnL+DnR)/2",
            lambda b: 0.5 * (np.array(b["eyeLookDownLeft"]) + np.array(b["eyeLookDownRight"])),
        ),
        ("geo_y_corners", lambda b: np.array(b["geo_y_corners"])),
        ("geo_y_lids", lambda b: np.array(b["geo_y_lids"])),
        ("ear", lambda b: np.array(b["ear"])),
        ("bs_blink (BlL+BlR)/2", lambda b: 0.5 * (np.array(b["eyeBlinkLeft"]) + np.array(b["eyeBlinkRight"]))),
    ]:
        c = fn(by_label["center"])
        d_l = cohen_d(fn(by_label["left"]), c)
        d_r = cohen_d(fn(by_label["right"]), c)
        d_u = cohen_d(fn(by_label["up"]), c)
        d_d = cohen_d(fn(by_label["down"]), c)
        d_b = cohen_d(fn(by_label["blink"]), c)
        print(
            f"{mode_name:<28} | L-C:{d_l:+6.2f} | R-C:{d_r:+6.2f} | U-C:{d_u:+6.2f} | D-C:{d_d:+6.2f} | B-C:{d_b:+6.2f}"
        )


def main() -> None:
    base = Path(__file__).resolve().parent.parent
    model = base / "models" / "face_landmarker.task"
    rec_dir = base / "recordings"
    videos = sorted(rec_dir.glob("cal_*.mp4"))
    for vp in videos:
        mp_json = vp.with_suffix(".json")
        if mp_json.exists():
            analyze_video(vp, mp_json, model, downscale_w=0)
    if videos:
        print("\n=== Comparing downscale 640px on first video ===")
        analyze_video(videos[0], videos[0].with_suffix(".json"), model, downscale_w=640)


if __name__ == "__main__":
    main()
