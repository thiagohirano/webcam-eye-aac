from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from .platform_utils import camera_label, is_macos, list_cameras, open_camera


class OneEuroFilter:
    """Speed-adaptive low-pass filter: smooth when still, responsive on saccades."""

    def __init__(self, min_cutoff: float = 1.6, beta: float = 0.9, d_cutoff: float = 1.0):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x_prev: Optional[float] = None
        self._dx_prev: float = 0.0
        self._t_prev: Optional[float] = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-4))
        return 1.0 / (1.0 + tau / max(dt, 1e-4))

    def reset(self) -> None:
        self._x_prev = None
        self._dx_prev = 0.0
        self._t_prev = None

    def __call__(self, x: float, t: float) -> float:
        if self._x_prev is None or self._t_prev is None:
            self._x_prev = x
            self._t_prev = t
            return x
        dt = max(t - self._t_prev, 1e-3)
        dx = (x - self._x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx_prev
        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * x + (1.0 - a) * self._x_prev
        self._x_prev = x_hat
        self._dx_prev = dx_hat
        self._t_prev = t
        return x_hat


@dataclass
class CalibrationData:
    center_x: float = 0.0
    center_y: float = 0.0
    left_x: float = -0.18
    right_x: float = 0.18
    up_y: float = -0.17
    down_y: float = 0.13
    ear_open: float = 0.38
    ear_closed: float = 0.14
    blink_open: float = 0.42
    blink_closed: float = 0.78
    cal_yaw: float = 0.0
    cal_pitch: float = -7.0
    calibrated: bool = False

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "CalibrationData":
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if "ear_open" not in data:
                    return cls()
                return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            except Exception:
                pass
        return cls()


@dataclass
class GazeSnapshot:
    face_detected: bool = False
    face_centered: bool = False
    face_box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    raw_x: float = 0.0
    raw_y: float = 0.0
    raw_ear: float = 0.38
    raw_blink: float = 0.0
    head_yaw: float = 0.0
    head_pitch: float = 0.0
    norm_x: float = 0.0
    norm_y: float = 0.0
    norm_blink: float = 0.0
    direction: str = "center"
    dwell_progress: float = 0.0
    brightness: float = 128.0
    low_light_boost: bool = False
    fps: float = 0.0
    position_status: str = "missing"  # "ok" | "adjust" | "missing"
    position_hint: str = "Aponte a câmera para o rosto"
    position_hint_key: str = "pos_no_face"
    awaiting_unlock: bool = False
    unlock_blinks: int = 0


class EyeTracker:
    """Self-healing webcam eye tracker with 3D head-pose compensation & positioning coach."""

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

    YAW_COMP_GAIN = 0.0086
    PITCH_COMP_GAIN = 0.0045

    def __init__(
        self,
        model_path: Path,
        calibration_path: Path,
        camera_index: int = 0,
        on_snapshot: Optional[Callable[[GazeSnapshot], None]] = None,
        on_gesture: Optional[Callable[[str], None]] = None,
        on_preview: Optional[Callable[[np.ndarray], None]] = None,
        on_dwell_abort: Optional[Callable[[str, float], None]] = None,
        on_raw_frame: Optional[Callable[[np.ndarray], None]] = None,
        on_unlock_event: Optional[Callable[[str], None]] = None,
    ):
        self.model_path = model_path
        self.calibration_path = calibration_path
        self.camera_index = camera_index
        self._requested_camera_index: Optional[int] = None
        self.on_snapshot = on_snapshot
        self.on_gesture = on_gesture
        self.on_preview = on_preview
        self.on_dwell_abort = on_dwell_abort
        self.on_raw_frame = on_raw_frame
        self.on_unlock_event = on_unlock_event

        self.calibration = CalibrationData.load(calibration_path)

        # Tunable settings
        self.dwell_ms: int = 750
        self.up_dwell_ms: int = 680
        self.blink_min_ms: int = 550
        self.blink_max_ms: int = 2400
        self.unlock_mode: str = "blink_or_other"  # "blink_or_other" | "neutral" | "double_blink"
        self.double_blink_window_ms: int = 1200
        self.double_blink_min_ms: int = 40
        self.double_blink_max_ms: int = 1200
        self.threshold_x: float = 0.50
        self.threshold_y: float = 0.55
        self.threshold_blink: float = 0.65
        self.enable_blink: bool = False
        self.preview_enabled: bool = False
        self.raw_frame_enabled: bool = False
        self.paused: bool = False

        # Calibration sample collection
        self._cal_lock = threading.Lock()
        self._cal_target: Optional[str] = None
        self._cal_samples: list[tuple[float, float, float, float, float, float]] = []

        # Filters & state
        self._fx = OneEuroFilter(min_cutoff=1.6, beta=0.9)
        self._fy = OneEuroFilter(min_cutoff=1.5, beta=0.8)
        self._fear = OneEuroFilter(min_cutoff=2.4, beta=0.5)
        self._fb = OneEuroFilter(min_cutoff=2.4, beta=0.5)

        self._dwell_dir: str = "center"
        self._dwell_acc: float = 0.0
        self._dwell_last_t: Optional[float] = None
        self._dwell_peak_progress: float = 0.0
        self._blink_pause_start: Optional[float] = None
        self._cooldown_until: float = 0.0
        self._needs_neutral: bool = False
        self._last_selected_dir: str = ""
        self._unlock_blink_count: int = 0
        self._unlock_blink_closed_at: Optional[float] = None
        self._unlock_first_blink_at: Optional[float] = None
        self._unlock_neutral_since: Optional[float] = None
        self._unlock_guard_until: float = 0.0
        self._blink_start: Optional[float] = None
        self._blink_fired: bool = False

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
        self.camera_error: str = ""

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="EyeTracker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)

    def restart(self) -> None:
        self.stop()
        self.camera_error = ""
        self.start()

    def set_camera_index(self, index: int) -> None:
        self._requested_camera_index = int(index)

    def start_calibration_step(self, target: str) -> None:
        with self._cal_lock:
            self._cal_target = target
            self._cal_samples = []

    def finish_calibration_step(self) -> tuple[bool, int]:
        with self._cal_lock:
            target = self._cal_target
            samples = list(self._cal_samples)
            self._cal_target = None
            self._cal_samples = []
        if not target or len(samples) < 5:
            return False, len(samples)

        arr = np.array(samples, dtype=np.float64)
        mx = float(np.median(arr[:, 0]))
        my = float(np.median(arr[:, 1]))
        m_ear = float(np.median(arr[:, 2]))
        m_blk = float(np.median(arr[:, 3]))
        m_yaw = float(np.median(arr[:, 4]))
        m_pit = float(np.median(arr[:, 5]))

        if target == "quick_center":
            dx = mx - self.calibration.center_x
            dy = my - self.calibration.center_y
            self.calibration.center_x = mx
            self.calibration.center_y = my
            self.calibration.left_x = min(self.calibration.left_x + dx, mx - 0.07)
            self.calibration.right_x = max(self.calibration.right_x + dx, mx + 0.07)
            self.calibration.up_y = min(self.calibration.up_y + dy, my - 0.07)
            self.calibration.down_y = max(self.calibration.down_y + dy, my + 0.07)
            self.calibration.ear_open = max(m_ear, 0.22)
            self.calibration.blink_open = m_blk
            self.calibration.cal_yaw = m_yaw
            self.calibration.cal_pitch = m_pit
            self.calibration.calibrated = True
            self.calibration.save(self.calibration_path)
            return True, len(samples)
        elif target == "center":
            self.calibration.center_x = mx
            self.calibration.center_y = my
            self.calibration.ear_open = max(m_ear, 0.22)
            self.calibration.blink_open = m_blk
            self.calibration.cal_yaw = m_yaw
            self.calibration.cal_pitch = m_pit
        elif target == "left":
            self.calibration.left_x = min(mx, self.calibration.center_x - 0.07)
        elif target == "right":
            self.calibration.right_x = max(mx, self.calibration.center_x + 0.07)
        elif target == "up":
            self.calibration.up_y = min(my, self.calibration.center_y - 0.07)
        elif target == "blink":
            self.calibration.ear_closed = min(float(np.percentile(arr[:, 2], 15)), self.calibration.ear_open - 0.10)
            self.calibration.blink_closed = max(float(np.percentile(arr[:, 3], 85)), self.calibration.blink_open + 0.16)

        if target in ("up", "blink", "right"):
            self.calibration.calibrated = True
            self.calibration.save(self.calibration_path)
        return True, len(samples)

    def reset_calibration(self) -> None:
        self.calibration = CalibrationData()
        self.calibration.save(self.calibration_path)

    def _create_landmarker(self) -> vision.FaceLandmarker:
        base_options = mp_python.BaseOptions(model_asset_path=str(self.model_path))
        options = vision.FaceLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.38,
            min_face_presence_confidence=0.38,
            min_tracking_confidence=0.38,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        return vision.FaceLandmarker.create_from_options(options)

    @staticmethod
    def _extract_head_pose(matrices) -> tuple[float, float]:
        if not matrices:
            return 0.0, -7.0
        M = matrices[0]
        sy = math.sqrt(float(M[0, 0]) ** 2 + float(M[1, 0]) ** 2)
        pitch = math.degrees(math.atan2(float(M[2, 1]), float(M[2, 2])))
        yaw = math.degrees(math.atan2(-float(M[2, 0]), sy))
        return yaw, pitch

    _POSITION_HINT_PT = {
        "pos_ok": "✓ Posição perfeita! Pode começar a usar",
        "pos_ok_night": "✓ Posição ótima! (Quarto escuro — Modo Noite ativo)",
        "pos_closer": "Aproxime um pouco o computador",
        "pos_farther": "Afaste um pouco o computador",
        "pos_left": "Mova o suporte um pouco para a ESQUERDA",
        "pos_right": "Mova o suporte um pouco para a DIREITA",
        "pos_up": "Incline a tela um pouco para CIMA",
        "pos_down": "Incline a tela um pouco para BAIXO",
        "pos_turn_face": "Gire a tela um pouco mais de frente para o rosto",
    }

    @classmethod
    def _evaluate_positioning_key(
        cls, box: tuple[float, float, float, float], yaw: float, low_light: bool
    ) -> tuple[str, str, bool]:
        """Returns (status, i18n_hint_key, centered) for stand positioning coach."""
        bx, by, bw, bh = box
        cx = bx + bw * 0.5
        cy = by + bh * 0.5

        hints: list[str] = []
        if bw < 0.16:
            hints.append("pos_closer")
        elif bw > 0.56:
            hints.append("pos_farther")

        if cx < 0.30:
            hints.append("pos_left")
        elif cx > 0.70:
            hints.append("pos_right")

        if cy < 0.24:
            hints.append("pos_up")
        elif cy > 0.76:
            hints.append("pos_down")

        if abs(yaw) > 22.0:
            hints.append("pos_turn_face")

        if not hints:
            if low_light:
                return "ok", "pos_ok_night", True
            return "ok", "pos_ok", True

        return "adjust", hints[0], False

    @classmethod
    def _evaluate_positioning(
        cls, box: tuple[float, float, float, float], yaw: float, low_light: bool
    ) -> tuple[str, str, bool]:
        """Plain-Portuguese hospital stand positioning instructions for nurses & family."""
        status, key, centered = cls._evaluate_positioning_key(box, yaw, low_light)
        return status, cls._POSITION_HINT_PT.get(key, key), centered

    def extract_signals(
        self, landmarks, blendshapes, matrices
    ) -> tuple[float, float, float, float, float, float, tuple[float, float, float, float]]:
        bs = {b.category_name: b.score for b in blendshapes} if blendshapes else {}
        yaw, pitch = self._extract_head_pose(matrices)

        l_out, l_in = landmarks[self.LEFT_EYE_OUTER], landmarks[self.LEFT_EYE_INNER]
        l_top, l_bot = landmarks[self.LEFT_EYE_TOP], landmarks[self.LEFT_EYE_BOTTOM]
        l_ix = sum(landmarks[i].x for i in self.LEFT_IRIS) / len(self.LEFT_IRIS)
        l_iy = sum(landmarks[i].y for i in self.LEFT_IRIS) / len(self.LEFT_IRIS)

        r_in, r_out = landmarks[self.RIGHT_EYE_INNER], landmarks[self.RIGHT_EYE_OUTER]
        r_top, r_bot = landmarks[self.RIGHT_EYE_TOP], landmarks[self.RIGHT_EYE_BOTTOM]
        r_ix = sum(landmarks[i].x for i in self.RIGHT_IRIS) / len(self.RIGHT_IRIS)
        r_iy = sum(landmarks[i].y for i in self.RIGHT_IRIS) / len(self.RIGHT_IRIS)

        l_w = max(abs(l_in.x - l_out.x), 1e-4)
        r_w = max(abs(r_out.x - r_in.x), 1e-4)

        l_rx = ((l_ix - min(l_out.x, l_in.x)) / l_w - 0.5) * 2.0
        r_rx = ((r_ix - min(r_in.x, r_out.x)) / r_w - 0.5) * 2.0
        geo_x = (l_rx + r_rx) * 0.5

        l_mid_y = (l_out.y + l_in.y) * 0.5
        r_mid_y = (r_in.y + r_out.y) * 0.5
        geo_y = (((l_iy - l_mid_y) / l_w) + ((r_iy - r_mid_y) / r_w)) * 1.5

        look_left_bs = (bs.get("eyeLookOutRight", 0.0) + bs.get("eyeLookInLeft", 0.0)) * 0.5
        look_right_bs = (bs.get("eyeLookOutLeft", 0.0) + bs.get("eyeLookInRight", 0.0)) * 0.5
        bs_x = (look_right_bs - look_left_bs) * 0.35

        look_down_bs = (bs.get("eyeLookDownLeft", 0.0) + bs.get("eyeLookDownRight", 0.0)) * 0.5
        look_up_bs = (bs.get("eyeLookUpLeft", 0.0) + bs.get("eyeLookUpRight", 0.0)) * 0.5

        yaw_comp = yaw * self.YAW_COMP_GAIN
        pitch_comp = (pitch - (-7.0)) * self.PITCH_COMP_GAIN

        raw_x = (0.72 * geo_x + 0.28 * bs_x) + yaw_comp
        raw_y = 0.52 * (look_down_bs - 0.58 - look_up_bs * 4.0) + 0.48 * (geo_y + 0.24) - pitch_comp

        ear = ((abs(l_bot.y - l_top.y) / l_w) + (abs(r_bot.y - r_top.y) / r_w)) * 0.5
        bs_blink = (bs.get("eyeBlinkLeft", 0.0) + bs.get("eyeBlinkRight", 0.0)) * 0.5

        xs = [landmarks[i].x for i in (10, 152, 234, 454)]
        ys = [landmarks[i].y for i in (10, 152, 234, 454)]
        box = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        return raw_x, raw_y, ear, bs_blink, yaw, pitch, box

    def normalize(self, raw_x: float, raw_y: float, ear: float, bs_blink: float) -> tuple[float, float, float]:
        c = self.calibration
        dx = raw_x - c.center_x
        if dx < 0:
            span = max(c.center_x - c.left_x, 0.08)
            nx = dx / span
        else:
            span = max(c.right_x - c.center_x, 0.08)
            nx = dx / span

        dy = raw_y - c.center_y
        if dy < 0:
            span_y = max(c.center_y - c.up_y, 0.08)
            ny = dy / span_y
        else:
            span_y = max(c.down_y - c.center_y, 0.08)
            ny = dy / span_y

        ear_span = max(c.ear_open - c.ear_closed, 0.12)
        ear_norm = (c.ear_open - ear) / ear_span
        blk_span = max(c.blink_closed - c.blink_open, 0.18)
        blk_norm = (bs_blink - c.blink_open) / blk_span
        nb = 0.65 * ear_norm + 0.35 * blk_norm

        return (
            float(np.clip(nx, -1.5, 1.5)),
            float(np.clip(ny, -1.5, 1.5)),
            float(np.clip(nb, 0.0, 1.5)),
        )

    def _reset_unlock_blinks(self) -> None:
        self._unlock_blink_count = 0
        self._unlock_blink_closed_at = None
        self._unlock_first_blink_at = None
        self._unlock_neutral_since = None

    def reset_unlock_state(self) -> None:
        self._needs_neutral = False
        self._last_selected_dir = ""
        self._cooldown_until = 0.0
        self._unlock_guard_until = 0.0
        self._reset_unlock_blinks()

    def _candidate_direction(self, nx: float, ny: float) -> str:
        eff_tx = self.threshold_x * (0.78 if self._dwell_dir in ("left", "right") and self._dwell_acc > 0.15 else 1.0)
        eff_ty = self.threshold_y * (0.78 if self._dwell_dir == "up" and self._dwell_acc > 0.15 else 1.0)
        up_score = -ny / max(eff_ty, 0.1)
        left_score = -nx / max(eff_tx, 0.1)
        right_score = nx / max(eff_tx, 0.1)
        if max(up_score, left_score, right_score) >= 1.0:
            if left_score >= right_score and left_score >= up_score * 0.90:
                return "left"
            if right_score >= left_score and right_score >= up_score * 0.90:
                return "right"
            if up_score >= 1.0:
                return "up"
        return "center"

    def _emit_abort_if_needed(self) -> None:
        if self._dwell_dir != "center" and self._dwell_peak_progress >= 0.35:
            if self.on_dwell_abort:
                self.on_dwell_abort(self._dwell_dir, round(self._dwell_peak_progress, 3))
        self._dwell_peak_progress = 0.0

    def update_gestures(self, nx: float, ny: float, nb: float, ear: float, now: float) -> tuple[str, float]:
        dt = 0.055 if self._dwell_last_t is None else float(np.clip(now - self._dwell_last_t, 0.005, 0.20))
        self._dwell_last_t = now

        if self.paused or self._cal_target is not None:
            self._dwell_dir = "center"
            self._dwell_acc = 0.0
            self._dwell_peak_progress = 0.0
            self._blink_start = None
            self._blink_pause_start = None
            self._needs_neutral = False
            self._last_selected_dir = ""
            self._reset_unlock_blinks()
            return "center", 0.0

        ear_close_hard = min(0.20, max(0.15, self.calibration.ear_open * 0.45))
        ear_close_soft = min(0.32, max(0.22, self.calibration.ear_open * 0.65))
        eyes_closed = (ear < ear_close_hard) or (nb >= self.threshold_blink and ear < ear_close_soft)
        eyes_open = (not eyes_closed) and (ear >= ear_close_hard + 0.03)

        if self.enable_blink:
            if eyes_closed:
                if self._blink_start is None:
                    self._blink_start = now
                    self._blink_fired = False
                held_ms = (now - self._blink_start) * 1000.0
                if self.blink_min_ms <= held_ms <= self.blink_max_ms and not self._blink_fired:
                    if now >= self._cooldown_until:
                        self._blink_fired = True
                        self._cooldown_until = now + 0.65
                        if self.on_gesture:
                            self.on_gesture("blink")
                progress = float(np.clip(held_ms / max(self.blink_min_ms, 1), 0.0, 1.0))
                return "blink", progress
            else:
                self._blink_start = None
                self._blink_fired = False

        if self._needs_neutral and self.unlock_mode == "blink_or_other":
            self._blink_pause_start = None
            if now >= self._unlock_guard_until:
                if eyes_closed:
                    if self._unlock_blink_closed_at is None:
                        self._unlock_blink_closed_at = now
                elif eyes_open and self._unlock_blink_closed_at is not None:
                    blink_ms = (now - self._unlock_blink_closed_at) * 1000.0
                    self._unlock_blink_closed_at = None
                    if self.double_blink_min_ms <= blink_ms <= self.double_blink_max_ms:
                        self._needs_neutral = False
                        self._last_selected_dir = ""
                        self._reset_unlock_blinks()
                        self._cooldown_until = now + 0.28
                        if self.on_unlock_event:
                            self.on_unlock_event("unlocked")
                        return "center", 0.0
            if self._needs_neutral:
                in_center = (
                    (not eyes_closed)
                    and abs(nx) < self.threshold_x * 0.55
                    and ny > -self.threshold_y * 0.55
                )
                if in_center and self._unlock_neutral_since is None:
                    self._unlock_neutral_since = now
                if (not eyes_closed) and now >= self._cooldown_until:
                    cand_other = self._candidate_direction(nx, ny)
                    if cand_other in ("left", "right") and cand_other != self._last_selected_dir:
                        self._needs_neutral = False
                        self._last_selected_dir = ""
                        self._reset_unlock_blinks()
                    elif (
                        cand_other == "up"
                        and self._last_selected_dir != "up"
                        and self._unlock_neutral_since is not None
                        and (now - self._unlock_neutral_since) >= 0.20
                    ):
                        self._needs_neutral = False
                        self._last_selected_dir = ""
                        self._reset_unlock_blinks()
                if self._needs_neutral:
                    return "center", 0.0

        if self._needs_neutral and self.unlock_mode == "double_blink":
            self._blink_pause_start = None
            if now < self._unlock_guard_until:
                return "center", 0.0
            if (
                self._unlock_blink_count == 1
                and self._unlock_blink_closed_at is None
                and self._unlock_first_blink_at is not None
                and (now - self._unlock_first_blink_at) > (self.double_blink_window_ms / 1000.0)
            ):
                self._reset_unlock_blinks()

            if eyes_closed:
                if self._unlock_blink_closed_at is None:
                    self._unlock_blink_closed_at = now
            elif eyes_open and self._unlock_blink_closed_at is not None:
                blink_ms = (now - self._unlock_blink_closed_at) * 1000.0
                self._unlock_blink_closed_at = None
                if self.double_blink_min_ms <= blink_ms <= self.double_blink_max_ms:
                    self._unlock_blink_count += 1
                    if self._unlock_blink_count == 1:
                        self._unlock_first_blink_at = now
                        if self.on_unlock_event:
                            self.on_unlock_event("blink1")
                    else:
                        self._needs_neutral = False
                        self._last_selected_dir = ""
                        self._reset_unlock_blinks()
                        self._cooldown_until = now + 0.28
                        if self.on_unlock_event:
                            self.on_unlock_event("unlocked")
                else:
                    self._reset_unlock_blinks()
            return "center", 0.0

        # Natural blink (< 400ms) PAUSES current dwell bar instead of nuking 95% progress to 0%!
        if eyes_closed:
            if self._blink_pause_start is None:
                self._blink_pause_start = now
            if (now - self._blink_pause_start) < 0.40 and self._dwell_dir != "center":
                return self._dwell_dir, float(np.clip(self._dwell_acc, 0.0, 1.0))
            self._dwell_acc = max(0.0, self._dwell_acc - dt * 1.5)
            return ("center", 0.0) if self._dwell_acc <= 0.0 else (self._dwell_dir, self._dwell_acc)
        else:
            self._blink_pause_start = None

        # Hysteresis: once actively dwelling in a direction (>15%), keep-alive threshold is 22% more forgiving
        cand = self._candidate_direction(nx, ny)

        if self._needs_neutral:
            if abs(nx) < self.threshold_x * 0.62 and ny > -self.threshold_y * 0.62:
                self._needs_neutral = False
                self._last_selected_dir = ""
                self._cooldown_until = now + 0.18
            return "center", 0.0

        if now < self._cooldown_until:
            return "center", 0.0

        # Leaky integrator: smooth decay instead of instant hard reset on brief 50ms micro-jitter
        if cand == "center":
            if self._dwell_dir != "center":
                self._dwell_acc = max(0.0, self._dwell_acc - dt / 0.42)
                if self._dwell_acc <= 0.01:
                    self._emit_abort_if_needed()
                    self._dwell_dir = "center"
                    self._dwell_acc = 0.0
                    return "center", 0.0
                return self._dwell_dir, float(self._dwell_acc)
            return "center", 0.0

        if cand != self._dwell_dir:
            if self._dwell_dir != "center" and self._dwell_acc > 0.05:
                # Rapidly drain opposite direction before switching
                self._dwell_acc = max(0.0, self._dwell_acc - dt / 0.18)
                if self._dwell_acc > 0.01:
                    return self._dwell_dir, float(self._dwell_acc)
                self._emit_abort_if_needed()
            self._dwell_dir = cand
            self._dwell_acc = 0.0
            self._dwell_peak_progress = 0.0

        target_sec = max((self.up_dwell_ms if cand == "up" else self.dwell_ms) / 1000.0, 0.15)
        self._dwell_acc = min(1.0, self._dwell_acc + dt / target_sec)
        self._dwell_peak_progress = max(self._dwell_peak_progress, self._dwell_acc)

        if self._dwell_acc >= 1.0:
            self._dwell_dir = "center"
            self._dwell_acc = 0.0
            self._dwell_peak_progress = 0.0
            self._needs_neutral = True
            self._last_selected_dir = cand
            self._reset_unlock_blinks()
            if self.unlock_mode in ("blink_or_other", "double_blink"):
                self._unlock_guard_until = now + 0.25
                self._cooldown_until = now + 0.35
            else:
                self._cooldown_until = now + 1.80
            if self.on_gesture:
                self.on_gesture(cand)
            return cand, 1.0

        return cand, float(self._dwell_acc)

    def _draw_preview(self, frame_bgr: np.ndarray, landmarks, snap: GazeSnapshot) -> np.ndarray:
        h, w = frame_bgr.shape[:2]
        out = frame_bgr.copy()

        # Oval face target guide + horizontal eye-level line for hospital stand alignment
        guide_color = (80, 230, 120) if snap.position_status == "ok" else (70, 190, 255)
        cv2.ellipse(out, (w // 2, h // 2), (int(w * 0.22), int(h * 0.36)), 0, 0, 360, guide_color, 2)
        eye_y = int(h * 0.44)
        cv2.line(out, (int(w * 0.34), eye_y), (int(w * 0.66), eye_y), guide_color, 1, cv2.LINE_AA)

        if landmarks is not None:
            for idx in (
                self.LEFT_EYE_OUTER,
                self.LEFT_EYE_INNER,
                self.LEFT_EYE_TOP,
                self.LEFT_EYE_BOTTOM,
                self.RIGHT_EYE_INNER,
                self.RIGHT_EYE_OUTER,
                self.RIGHT_EYE_TOP,
                self.RIGHT_EYE_BOTTOM,
            ):
                p = landmarks[idx]
                cv2.circle(out, (int(p.x * w), int(p.y * h)), 2, (0, 230, 255), -1)

            for iris in (self.LEFT_IRIS, self.RIGHT_IRIS):
                ix = int(sum(landmarks[i].x for i in iris) / len(iris) * w)
                iy = int(sum(landmarks[i].y for i in iris) / len(iris) * h)
                cv2.circle(out, (ix, iy), 4, (80, 255, 130), -1)

        return out

    def _open_camera(self, index: int) -> Optional[cv2.VideoCapture]:
        return open_camera(index)

    def _run(self) -> None:
        if not self.model_path.exists():
            self.camera_error = "Modelo face_landmarker.task não encontrado (execute python -m app.download_models)"
            if self.on_snapshot:
                self.on_snapshot(
                    GazeSnapshot(
                        face_detected=False,
                        position_status="missing",
                        position_hint=self.camera_error,
                        position_hint_key="pos_missing_model",
                    )
                )
            return

        landmarker = self._create_landmarker()
        cap: Optional[cv2.VideoCapture] = None
        last_face_time = time.monotonic()
        last_ts_ms = 0
        fps_ema = 18.0
        prev_loop = time.monotonic()
        read_failures = 0

        try:
            while not self._stop_event.is_set():
                # Handle live camera index switch
                if self._requested_camera_index is not None:
                    self.camera_index = self._requested_camera_index
                    self._requested_camera_index = None
                    if cap is not None:
                        cap.release()
                        cap = None

                # Self-healing camera auto-reconnect
                if cap is None:
                    cap = self._open_camera(self.camera_index)
                    if cap is None:
                        self.camera_error = f"Reconectando câmera ({camera_label(self.camera_index)})..."
                        hint_key = "pos_cam_macos_perm" if is_macos() else "pos_cam_disconnected"
                        hint_txt = (
                            "Sem acesso à câmera — libere em Ajustes do Sistema → Privacidade e Segurança → Câmera"
                            if is_macos()
                            else "Câmera desconectada — tentando reconectar..."
                        )
                        if self.on_snapshot:
                            self.on_snapshot(
                                GazeSnapshot(
                                    face_detected=False,
                                    position_status="missing",
                                    position_hint=hint_txt,
                                    position_hint_key=hint_key,
                                )
                            )
                        time.sleep(1.2)
                        continue
                    self.camera_error = ""
                    read_failures = 0

                loop_start = time.monotonic()
                ok, frame = cap.read()
                if not ok or frame is None:
                    read_failures += 1
                    if read_failures >= 10:
                        cap.release()
                        cap = None
                        read_failures = 0
                    time.sleep(0.05)
                    continue
                read_failures = 0

                fh, fw = frame.shape[:2]
                if fw > 640:
                    scale = 640.0 / fw
                    small = cv2.resize(frame, (640, int(round(fh * scale))), interpolation=cv2.INTER_AREA)
                else:
                    small = frame
                small = cv2.flip(small, 1)

                if self.raw_frame_enabled and self.on_raw_frame:
                    self.on_raw_frame(small)

                gray_mean = float(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).mean())
                low_light = gray_mean < 68.0
                proc_bgr = small
                if low_light:
                    ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
                    ycrcb[:, :, 0] = self._clahe.apply(ycrcb[:, :, 0])
                    proc_bgr = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)

                rgb = cv2.cvtColor(proc_bgr, cv2.COLOR_BGR2RGB)
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

                ts_ms = int(time.monotonic() * 1000)
                if ts_ms <= last_ts_ms:
                    ts_ms = last_ts_ms + 1
                last_ts_ms = ts_ms

                result = landmarker.detect_for_video(mp_img, ts_ms)
                now = time.monotonic()
                dt = max(now - prev_loop, 1e-3)
                prev_loop = now
                fps_ema = 0.85 * fps_ema + 0.15 * (1.0 / dt)

                snap = GazeSnapshot(brightness=gray_mean, low_light_boost=low_light, fps=fps_ema)
                landmarks = None

                if result.face_landmarks:
                    last_face_time = now
                    landmarks = result.face_landmarks[0]
                    blendshapes = result.face_blendshapes[0] if result.face_blendshapes else None
                    matrices = result.facial_transformation_matrixes

                    raw_x, raw_y, ear, bs_blink, yaw, pitch, box = self.extract_signals(
                        landmarks, blendshapes, matrices
                    )
                    fx = self._fx(raw_x, now)
                    fy = self._fy(raw_y, now)
                    fear = self._fear(ear, now)
                    fb = self._fb(bs_blink, now)

                    with self._cal_lock:
                        if self._cal_target is not None:
                            self._cal_samples.append((fx, fy, fear, fb, yaw, pitch))

                    nx, ny, nb = self.normalize(fx, fy, fear, fb)
                    direction, progress = self.update_gestures(nx, ny, nb, fear, now)
                    pos_status, pos_hint_key, centered = self._evaluate_positioning_key(box, yaw, low_light)
                    pos_hint = self._POSITION_HINT_PT.get(pos_hint_key, pos_hint_key)

                    snap.face_detected = True
                    snap.face_centered = centered
                    snap.face_box = box
                    snap.raw_x = fx
                    snap.raw_y = fy
                    snap.raw_ear = fear
                    snap.raw_blink = fb
                    snap.head_yaw = yaw
                    snap.head_pitch = pitch
                    snap.norm_x = nx
                    snap.norm_y = ny
                    snap.norm_blink = nb
                    snap.direction = direction
                    snap.dwell_progress = progress
                    snap.position_status = pos_status
                    snap.position_hint = pos_hint
                    snap.position_hint_key = pos_hint_key
                    snap.awaiting_unlock = self._needs_neutral
                    snap.unlock_blinks = self._unlock_blink_count
                else:
                    self._emit_abort_if_needed()
                    self._dwell_dir = "center"
                    self._dwell_acc = 0.0
                    self._unlock_blink_closed_at = None
                    snap.position_status = "missing"
                    snap.position_hint = "Nenhum rosto detectado — aponte a tela para o rosto"
                    snap.position_hint_key = "pos_no_face"
                    snap.awaiting_unlock = self._needs_neutral
                    snap.unlock_blinks = self._unlock_blink_count

                if self.on_snapshot:
                    self.on_snapshot(snap)

                if self.preview_enabled and self.on_preview:
                    preview = self._draw_preview(proc_bgr, landmarks, snap)
                    self.on_preview(preview)

                active = (now - last_face_time) < 3.0 or self.preview_enabled or self.raw_frame_enabled
                target_period = (1.0 / 18.0) if active else (1.0 / 6.0)
                elapsed = time.monotonic() - loop_start
                if elapsed < target_period:
                    time.sleep(target_period - elapsed)
        finally:
            landmarker.close()
            if cap is not None:
                cap.release()
