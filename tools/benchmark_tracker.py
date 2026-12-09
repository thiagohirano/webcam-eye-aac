from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
from app.eye_tracker import CalibrationData, EyeTracker


def replay_video(video_path: Path, model_path: Path, calibrate_on_self: bool) -> None:
    meta = json.loads(video_path.with_suffix(".json").read_text(encoding="utf-8"))
    frames_meta = meta["frames"]

    # First extract all signals once
    opts = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        output_face_blendshapes=True,
        output_facial_transformation_matrixes=True,
    )
    lmk = vision.FaceLandmarker.create_from_options(opts)
    with tempfile.TemporaryDirectory() as tmp_dir:
        tr = EyeTracker(model_path, Path(tmp_dir) / "dummy_cal.json")
        tr.calibration = CalibrationData()  # clean zero-shot defaults

        cap = cv2.VideoCapture(str(video_path))
        rows = []
        for fm in frames_meta:
            ok, frame = cap.read()
            if not ok:
                break
            small = cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            res = lmk.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(fm["t"] * 1000) + 1)
            if not res.face_landmarks:
                continue
            raw_x, raw_y, ear, bs_blink, yaw, pitch, _ = tr.extract_signals(
                res.face_landmarks[0], res.face_blendshapes[0], res.facial_transformation_matrixes
            )
            rows.append((fm["t"], fm["step"], fm["label"], fm["step_elapsed"], raw_x, raw_y, ear, bs_blink, yaw, pitch))
        cap.release()
        lmk.close()

        if calibrate_on_self:
            # Simulate guided calibration using the steady-state part of each step
            for target in ("center", "left", "right", "up"):
                pts = [(r[4], r[5], r[6], r[7], r[8], r[9]) for r in rows if r[2] == target and r[3] >= 1.0]
                tr.start_calibration_step(target)
                tr._cal_samples = pts
                tr.finish_calibration_step()

        events: list[tuple[float, str, str]] = []  # (t, true_label, fired_gesture)
        tr._fx.reset(); tr._fy.reset(); tr._fear.reset(); tr._fb.reset()
        tr.on_gesture = lambda g: events.append((cur_t, cur_label, g))

        for t, step, label, elapsed, raw_x, raw_y, ear, bs_blink, yaw, pitch in rows:
            cur_t = t
            cur_label = label
            fx = tr._fx(raw_x, t)
            fy = tr._fy(raw_y, t)
            fear = tr._fear(ear, t)
            fb = tr._fb(bs_blink, t)
            nx, ny, nb = tr.normalize(fx, fy, fear, fb)
            tr.update_gestures(nx, ny, nb, fear, t)

        mode = "CALIBRATED" if calibrate_on_self else "ZERO-SHOT "
        # Check expected gestures: left, right, up should fire inside their step; center/down should have 0 fires
        expected = ["left", "right", "up"]
        hits = {e: sum(1 for _, tl, fg in events if tl == e and fg == e) for e in expected}
        wrong = [(round(t, 2), tl, fg) for t, tl, fg in events if fg != tl]
        print(f"[{mode}] {video_path.name} | hits={hits} | false_positives={len(wrong)} {wrong}")


def main() -> None:
    base = ROOT_DIR
    model = base / "models" / "face_landmarker.task"
    for vp in sorted((base / "recordings").glob("cal_*.mp4")):
        replay_video(vp, model, calibrate_on_self=False)
        replay_video(vp, model, calibrate_on_self=True)


if __name__ == "__main__":
    main()
