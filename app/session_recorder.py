from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

from .platform_utils import VoiceRecorder


class SessionRecorder:
    """
    Records rich, low-overhead UX + eye-tracking feedback sessions:
      - events.jsonl: UI transitions, eye gestures, hesitation/aborted dwells, friction markers (M), 5 Hz gaze samples
      - snapshots/*.png: QML window screenshots captured on every screen change & friction marker
      - webcam.mp4 (optional): synced 640x360 webcam stream for offline tracker replay
      - feedback.json + optional feedback.wav (cross-platform voice note)
    """

    def __init__(self, sessions_dir: Path):
        self.sessions_dir = sessions_dir
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._active = False
        self._session_dir: Optional[Path] = None
        self._events_file = None
        self._start_t: float = 0.0
        self._last_gaze_t: float = 0.0
        self._snapshot_count: int = 0
        self._marker_count: int = 0

        self._record_video: bool = True
        self._writer: Optional[cv2.VideoWriter] = None
        self._video_size: Optional[tuple[int, int]] = None

        self._voice_recorder = VoiceRecorder()
        self._voice_path: Optional[Path] = None

    @property
    def active(self) -> bool:
        return self._active

    @property
    def session_dir(self) -> Optional[Path]:
        return self._session_dir

    @property
    def marker_count(self) -> int:
        return self._marker_count

    @property
    def elapsed_seconds(self) -> float:
        return (time.monotonic() - self._start_t) if self._active else 0.0

    def start(self, record_video: bool = True, metadata: Optional[dict[str, Any]] = None) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sdir = self.sessions_dir / f"session_{stamp}"
        (sdir / "snapshots").mkdir(parents=True, exist_ok=True)

        with self._lock:
            self._session_dir = sdir
            self._events_file = (sdir / "events.jsonl").open("w", encoding="utf-8")
            self._start_t = time.monotonic()
            self._last_gaze_t = 0.0
            self._snapshot_count = 0
            self._marker_count = 0
            self._record_video = record_video
            self._writer = None
            self._video_size = None
            self._active = True

        self.log_event("session_start", metadata or {})
        return sdir

    def log_event(self, kind: str, data: Optional[dict[str, Any]] = None) -> None:
        if not self._active:
            return
        entry = {
            "t": round(time.monotonic() - self._start_t, 3),
            "kind": kind,
            **(data or {}),
        }
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._lock:
            if self._events_file:
                self._events_file.write(line)
                self._events_file.flush()

    def log_gaze_sample(self, data: dict[str, Any]) -> None:
        if not self._active:
            return
        now = time.monotonic()
        if now - self._last_gaze_t < 0.10:  # 10 Hz telemetry (captures blinks cleanly)
            return
        self._last_gaze_t = now
        self.log_event("gaze", data)

    def write_video_frame(self, bgr: np.ndarray) -> None:
        if not self._active or not self._record_video:
            return
        with self._lock:
            if not self._active or self._session_dir is None:
                return
            h, w = bgr.shape[:2]
            if self._writer is None:
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                self._writer = cv2.VideoWriter(str(self._session_dir / "webcam.mp4"), fourcc, 15.0, (w, h))
                self._video_size = (w, h)
            if self._video_size == (w, h) and self._writer.isOpened():
                self._writer.write(bgr)

    def save_snapshot(self, qimage, reason: str) -> Optional[str]:
        if not self._active or self._session_dir is None or qimage is None:
            return None
        self._snapshot_count += 1
        t_str = f"{time.monotonic() - self._start_t:06.2f}s"
        safe_reason = "".join(c if c.isalnum() or c in "_-" else "_" for c in reason)[:28]
        fname = f"{self._snapshot_count:03d}_{t_str}_{safe_reason}.png"
        out_path = self._session_dir / "snapshots" / fname
        qimage.save(str(out_path))
        self.log_event("snapshot", {"file": f"snapshots/{fname}", "reason": reason})
        return fname

    def mark_friction(self, screen: str, note: str = "") -> int:
        if not self._active:
            return 0
        self._marker_count += 1
        self.log_event("friction_marker", {"index": self._marker_count, "screen": screen, "note": note})
        return self._marker_count

    def stop(self) -> Optional[Path]:
        if not self._active:
            return self._session_dir
        self.log_event("session_end", {"duration_s": round(time.monotonic() - self._start_t, 2)})
        with self._lock:
            self._active = False
            if self._writer is not None:
                self._writer.release()
                self._writer = None
            if self._events_file is not None:
                self._events_file.close()
                self._events_file = None
            return self._session_dir

    # ---------- Optional Voice Feedback Note ----------

    def start_voice_feedback(self) -> bool:
        if self._session_dir is None:
            return False
        self._voice_path = self._session_dir / "feedback.wav"
        return self._voice_recorder.start(self._voice_path)

    def stop_voice_feedback(self) -> bool:
        return self._voice_recorder.stop()

    def save_feedback(self, task: str, rating: int, notes: str) -> Optional[Path]:
        self.stop_voice_feedback()
        if self._session_dir is None:
            return None
        fb = {
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "task": task,
            "rating": int(rating),
            "notes": notes.strip(),
            "has_voice_note": bool(self._voice_path and self._voice_path.exists()),
            "has_webcam_video": (self._session_dir / "webcam.mp4").exists(),
        }
        out = self._session_dir / "feedback.json"
        out.write_text(json.dumps(fb, indent=2, ensure_ascii=False), encoding="utf-8")
        return out
