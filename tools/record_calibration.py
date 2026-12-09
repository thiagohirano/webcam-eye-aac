from __future__ import annotations

import json
import os
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickImageProvider

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.platform_utils import configure_qt_platform, open_camera


STEPS = [
    ("center", "1/9 · CENTRO", "Mantenha a cabeça parada e olhe para o CENTRO", 0.50, 0.50, 3.5),
    ("left", "2/9 · ESQUERDA", "Mexa SÓ OS OLHOS para a ESQUERDA", 0.08, 0.50, 3.5),
    ("center", "3/9 · CENTRO", "Volte os olhos para o CENTRO", 0.50, 0.50, 2.5),
    ("right", "4/9 · DIREITA", "Mexa SÓ OS OLHOS para a DIREITA", 0.92, 0.50, 3.5),
    ("center", "5/9 · CENTRO", "Volte os olhos para o CENTRO", 0.50, 0.50, 2.5),
    ("up", "6/9 · CIMA", "Mexa SÓ OS OLHOS para CIMA", 0.50, 0.08, 3.5),
    ("center", "7/9 · CENTRO", "Volte os olhos para o CENTRO", 0.50, 0.50, 2.5),
    ("down", "8/9 · BAIXO", "Mexa SÓ OS OLHOS para BAIXO", 0.50, 0.92, 3.5),
    ("blink", "9/9 · PISCADA LONGA", "Olhe para o centro e feche os olhos 2x (~0,7s cada)", 0.50, 0.50, 4.0),
]


class PreviewProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._lock = threading.Lock()
        self._img = QImage(640, 360, QImage.Format.Format_RGB888)
        self._img.fill(0x0F172A)

    def update_bgr(self, bgr: np.ndarray) -> None:
        h, w = bgr.shape[:2]
        if w > 640:
            bgr = cv2.resize(bgr, (640, int(round(h * 640.0 / w))), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        rh, rw, ch = rgb.shape
        img = QImage(rgb.data, rw, rh, ch * rw, QImage.Format.Format_RGB888).copy()
        with self._lock:
            self._img = img

    def requestImage(self, id_str: str, size, requestedSize):  # noqa: N802
        with self._lock:
            return self._img.copy()


class RecorderController(QObject):
    stateChanged = Signal()
    previewReady = Signal()
    _sigPreview = Signal(object)

    def __init__(self, recordings_dir: Path, preview: PreviewProvider, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.recordings_dir = recordings_dir
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        self.preview = preview

        self._recording = False
        self._step_idx = 0
        self._step_elapsed = 0.0
        self._status = "Posicione seu rosto no quadro e clique em GRAVAR (ou Espaço)"
        self._last_saved = ""
        self._preview_seq = 0
        self._camera_res = ""
        self._fps = 0.0

        self._lock = threading.Lock()
        self._writer: Optional[cv2.VideoWriter] = None
        self._video_path: Optional[Path] = None
        self._meta_path: Optional[Path] = None
        self._frame_labels: list[dict] = []
        self._frame_idx = 0
        self._rec_start_t = 0.0
        self._current_label = "idle"
        self._current_step_num = -1

        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._cam_loop, daemon=True)

        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._on_tick)

        self._sigPreview.connect(self._on_preview)

    def start(self) -> None:
        self._thread.start()

    def shutdown(self) -> None:
        self._timer.stop()
        self._finish_recording(save=False)
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)

    @Slot(object)
    def _on_preview(self, bgr: np.ndarray) -> None:
        self.preview.update_bgr(bgr)
        self._preview_seq += 1
        self.previewReady.emit()

    def _cam_loop(self) -> None:
        cap = open_camera(0)
        if cap is None:
            self._status = "Erro: não foi possível abrir a câmera padrão"
            self.stateChanged.emit()
            return

        prev_t = time.monotonic()
        fps_ema = 25.0
        frame_count = 0

        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    time.sleep(0.02)
                    continue

                now = time.monotonic()
                dt = max(now - prev_t, 1e-3)
                prev_t = now
                fps_ema = 0.85 * fps_ema + 0.15 * (1.0 / dt)
                self._fps = round(fps_ema, 1)

                h, w = frame.shape[:2]
                if not self._camera_res:
                    self._camera_res = f"{w}x{h}"
                    self.stateChanged.emit()

                # Mirror horizontally so left/right on screen match camera image directly
                mirrored = cv2.flip(frame, 1)

                with self._lock:
                    if self._writer is not None:
                        self._writer.write(mirrored)
                        self._frame_labels.append(
                            {
                                "frame": self._frame_idx,
                                "t": round(now - self._rec_start_t, 4),
                                "step": self._current_step_num,
                                "label": self._current_label,
                                "step_elapsed": round(self._step_elapsed, 3),
                            }
                        )
                        self._frame_idx += 1

                # Throttle preview updates slightly while recording so video write stays smooth
                frame_count += 1
                if frame_count % 2 == 0:
                    self._sigPreview.emit(mirrored)
        finally:
            cap.release()

    @Slot()
    def startRecording(self) -> None:
        if self._recording:
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        video_path = self.recordings_dir / f"cal_{stamp}.mp4"
        meta_path = self.recordings_dir / f"cal_{stamp}.json"

        # Parse current resolution (fallback 1280x720)
        w, h = 1280, 720
        if "x" in self._camera_res:
            try:
                w, h = map(int, self._camera_res.split("x"))
            except Exception:
                pass

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(str(video_path), fourcc, 25.0, (w, h))
        if not writer.isOpened():
            self._status = "Erro ao criar arquivo de vídeo."
            self.stateChanged.emit()
            return

        with self._lock:
            self._writer = writer
            self._video_path = video_path
            self._meta_path = meta_path
            self._frame_labels = []
            self._frame_idx = 0
            self._rec_start_t = time.monotonic()
            self._step_idx = 0
            self._step_elapsed = 0.0
            self._current_step_num = 0
            self._current_label = STEPS[0][0]

        self._recording = True
        self._status = "Gravando..."
        self._timer.start()
        self.stateChanged.emit()

    @Slot()
    def cancelRecording(self) -> None:
        if not self._recording:
            return
        self._timer.stop()
        self._finish_recording(save=False)
        self._status = "Gravação cancelada. Pronto para tentar novamente."
        self.stateChanged.emit()

    def _on_tick(self) -> None:
        if not self._recording:
            return
        self._step_elapsed += 0.05
        dur = STEPS[self._step_idx][5]
        if self._step_elapsed >= dur:
            if self._step_idx + 1 < len(STEPS):
                self._step_idx += 1
                self._step_elapsed = 0.0
                with self._lock:
                    self._current_step_num = self._step_idx
                    self._current_label = STEPS[self._step_idx][0]
            else:
                self._timer.stop()
                self._finish_recording(save=True)
                return
        self.stateChanged.emit()

    def _finish_recording(self, save: bool) -> None:
        with self._lock:
            writer = self._writer
            self._writer = None
            vpath = self._video_path
            mpath = self._meta_path
            frames = list(self._frame_labels)
            self._current_label = "idle"
            self._current_step_num = -1

        if writer is not None:
            writer.release()

        self._recording = False
        if save and vpath and mpath:
            meta = {
                "video": vpath.name,
                "resolution": self._camera_res,
                "mirrored": True,
                "steps": [
                    {
                        "index": i,
                        "label": s[0],
                        "title": s[1],
                        "dot_x": s[3],
                        "dot_y": s[4],
                        "duration": s[5],
                    }
                    for i, s in enumerate(STEPS)
                ],
                "frames": frames,
            }
            mpath.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
            self._last_saved = str(vpath)
            self._status = f"Salvo! ({len(frames)} frames) — pode gravar outro vídeo ou fechar."
        elif not save and vpath and vpath.exists():
            try:
                vpath.unlink()
            except Exception:
                pass
        self.stateChanged.emit()

    # ---------- QML Properties ----------

    @Property(bool, notify=stateChanged)
    def recording(self) -> bool:
        return self._recording

    @Property(str, notify=stateChanged)
    def stepTitle(self) -> str:
        return STEPS[self._step_idx][1]

    @Property(str, notify=stateChanged)
    def stepInstruction(self) -> str:
        return STEPS[self._step_idx][2]

    @Property(float, notify=stateChanged)
    def dotX(self) -> float:
        return STEPS[self._step_idx][3]

    @Property(float, notify=stateChanged)
    def dotY(self) -> float:
        return STEPS[self._step_idx][4]

    @Property(float, notify=stateChanged)
    def stepProgress(self) -> float:
        dur = STEPS[self._step_idx][5]
        return max(0.0, min(1.0, self._step_elapsed / dur))

    @Property(str, notify=stateChanged)
    def statusText(self) -> str:
        return self._status

    @Property(str, notify=stateChanged)
    def lastSaved(self) -> str:
        return self._last_saved

    @Property(str, notify=stateChanged)
    def cameraInfo(self) -> str:
        return f"{self._camera_res} · {self._fps} fps"

    @Property(int, notify=previewReady)
    def previewSeq(self) -> int:
        return self._preview_seq


def main() -> int:
    configure_qt_platform()

    app = QGuiApplication(sys.argv)
    base_dir = Path(__file__).resolve().parent.parent
    preview = PreviewProvider()
    rec = RecorderController(base_dir / "recordings", preview, parent=app)

    engine = QQmlApplicationEngine(parent=app)
    engine.addImageProvider("recpreview", preview)
    engine.rootContext().setContextProperty("rec", rec)
    engine.load(str(Path(__file__).resolve().parent / "Recorder.qml"))

    if not engine.rootObjects():
        return 1

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    app.aboutToQuit.connect(rec.shutdown)
    rec.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
