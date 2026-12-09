from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider, QQuickWindow

from .aac_logic import AlphabeticalHalvesKeyboard, PhrasesStore
from .download_models import (
    DownloadCancelled,
    download_language_bundle,
    download_voice_assets,
)
from .eye_tracker import EyeTracker, GazeSnapshot
from .i18n import DEFAULT_LOCALE, LocaleManager
from .platform_utils import camera_label, list_cameras, read_battery_status
from .session_recorder import SessionRecorder
from .tts_engine import TTSEngine


class CameraPreviewProvider(QQuickImageProvider):
    """Zero-HTTP in-memory QQuickImageProvider for caregiver & positioning preview."""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._lock = threading.Lock()
        self._image = QImage(640, 360, QImage.Format.Format_RGB888)
        self._image.fill(0x111827)

    def update_frame(self, bgr: np.ndarray) -> None:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        img = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888).copy()
        with self._lock:
            self._image = img

    def requestImage(self, id_str: str, size, requestedSize):  # noqa: N802
        with self._lock:
            return self._image.copy()


def _resolve_local_path(url_or_path: str) -> Path:
    raw = (url_or_path or "").strip()
    if raw.startswith("file:"):
        local = QUrl(raw).toLocalFile()
        if local:
            return Path(local)
    return Path(raw)


class AppController(QObject):
    """Main bridge between EyeTracker, Multi-Language TTS, Alphabetical AAC, SessionRecorder, and Qt6 QML."""

    gazeUpdated = Signal()
    boardChanged = Signal()
    speechChanged = Signal()
    settingsChanged = Signal()
    calibrationChanged = Signal()
    sessionChanged = Signal()
    previewFrameReady = Signal()
    downloadChanged = Signal()
    phrasesChanged = Signal()
    toastRequested = Signal(str, str)

    _sigSnapshot = Signal(object)
    _sigGesture = Signal(str)
    _sigPreview = Signal(object)
    _sigDwellAbort = Signal(str, float)
    _sigUnlockEvent = Signal(str)
    _sigDownloadProgress = Signal(str, float)
    _sigDownloadDone = Signal(bool, str, str)

    def __init__(self, base_dir: Path, preview_provider: CameraPreviewProvider, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.base_dir = base_dir
        self.data_dir = base_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.models_dir = base_dir / "models"
        self.settings_path = self.data_dir / "settings.json"
        self.preview_provider = preview_provider
        self._window: Optional[QQuickWindow] = None
        self._is_first_launch = not self.settings_path.exists()

        # Pluggable i18n (built-in app/locales + optional user locales/)
        self.i18n = LocaleManager(extra_dirs=[base_dir / "locales"], initial_code=DEFAULT_LOCALE)
        self.recorder = SessionRecorder(base_dir / "sessions")

        # Settings
        self._language: str = DEFAULT_LOCALE
        self._patient_name: str = ""
        self._voice_name: str = "en_US-lessac-medium"
        self._speech_speed: float = 1.0
        self._phrase_preset: str = "hospital_traqueo"
        self._control_mode: str = "halves"
        self._scan_trigger: str = "up"
        self._scan_interval_ms: int = 2000
        self._dwell_ms: int = 750
        self._sensitivity: str = "media"
        self._unlock_mode: str = "blink_or_other"
        self._double_blink_window_ms: int = 1200
        self._sound_cues: bool = True
        self._camera_index: int = 0
        self._cameras: list[dict] = [{"index": 0, "name": f"Camera ({camera_label(0)})"}]
        self._record_webcam: bool = True
        self._onboarding_done: bool = not self._is_first_launch

        # Modal / overlay flags
        self._paused: bool = False
        self._caregiver_open: bool = False
        self._position_open: bool = False
        self._history_open: bool = False
        self._feedback_open: bool = False
        self._onboarding_open: bool = False
        self._onboarding_step: int = 0
        self._manage_phrases_cat: str = "conversa"

        self._voice_recording: bool = False
        self._has_voice_note: bool = False
        self._last_session_name: str = ""
        self._mission_active: bool = False
        self._mission_idx: int = 0
        self._mission_start_t: float = 0.0
        self._mission_gestures: int = 0
        self._mission_aborts: int = 0
        self._mission_results: list[dict[str, Any]] = []
        # Wizard state: "idle" | "intro" | "position" | "calibrate" | "missions" | "feedback"
        self._wizard_stage: str = "idle"
        self._wizard_tester: str = ""

        # Model / Voice in-app download state
        self._downloading_models: bool = False
        self._download_progress: float = 0.0
        self._download_status: str = ""
        self._download_cancel_event = threading.Event()

        # Bedside health monitors (face lost >8s, low battery when unplugged)
        self._face_lost_ticks: int = 0
        self._face_lost_alert: bool = False
        self._battery_low: bool = False
        self._battery_pct: int = 100

        # Live gaze snapshot
        self._snap = GazeSnapshot()
        self._preview_seq: int = 0

        # Screen & binary-split state
        self._screen: str = "home"
        self._split_stack: list[list[dict[str, Any]]] = []
        self._nav_index: int = 0
        self._scan_slot: int = 0

        # Spoken feedback & history
        self._last_real_spoken: str = ""
        self._last_real_spoken_alert: bool = False
        self._last_spoken: str = ""
        self._last_spoken_accent: str = "#38bdf8"
        self._history: list[dict[str, str]] = []

        # Guided calibration state
        self._cal_active: bool = False
        self._cal_quick_mode: bool = False
        self._cal_step_index: int = 0
        self._cal_steps: list[tuple[str, str, str, float, float]] = []
        self._cal_countdown: float = 0.0
        self._cal_capturing: bool = False

        # Timers
        self._scan_timer = QTimer(self)
        self._scan_timer.timeout.connect(self._on_scan_tick)

        self._cal_timer = QTimer(self)
        self._cal_timer.setInterval(100)
        self._cal_timer.timeout.connect(self._on_cal_tick)

        self._rec_timer = QTimer(self)
        self._rec_timer.setInterval(500)
        self._rec_timer.timeout.connect(lambda: self.sessionChanged.emit())

        # Health timer (1s): tracks prolonged face loss (>8s) and checks battery every 30s
        self._health_ticks = 0
        self._health_timer = QTimer(self)
        self._health_timer.setInterval(1000)
        self._health_timer.timeout.connect(self._on_health_tick)

        # Load settings first so language, voice, speed & camera_index are respected
        self._load_settings()
        self.i18n.set_language(self._language)
        self._language = self.i18n.code
        self._wizard_tester = self.i18n.t("wizard_tester_patient")
        self._last_spoken = self.i18n.t("initial_last_spoken")
        self._rebuild_cal_steps(quick=False)

        pack = self.i18n.current
        self.phrases = PhrasesStore(
            path=self._phrases_path_for(self._language),
            presets=pack.presets,
            default_preset=self._phrase_preset,
            base_speakables=self._base_speakables(),
        )
        self.keyboard = AlphabeticalHalvesKeyboard(
            learned_path=self._learned_path_for(self._language),
            alphabet_left=pack.alphabet_left,
            alphabet_right=pack.alphabet_right,
            base_words=pack.base_words,
            labels=self._keyboard_labels(),
        )
        self.tts = TTSEngine(
            self.models_dir,
            self.data_dir / "tts_cache",
            voice_name=self._voice_name,
            language=self._language,
            espeak_voice=pack.espeak_voice,
            speech_speed=self._speech_speed,
        )
        self._voice_name = self.tts.set_language(
            self._language,
            pack.espeak_voice,
            preferred_voice=self._voice_name,
            locale_voices=pack.default_voices,
        )

        self._model_path = self.models_dir / "face_landmarker.task"
        self.tracker = EyeTracker(
            model_path=self._model_path,
            calibration_path=self.data_dir / "calibration.json",
            camera_index=self._camera_index,
            on_snapshot=lambda s: self._sigSnapshot.emit(s),
            on_gesture=lambda g: self._sigGesture.emit(g),
            on_preview=lambda f: self._sigPreview.emit(f),
            on_dwell_abort=lambda d, p: self._sigDwellAbort.emit(d, p),
            on_raw_frame=self.recorder.write_video_frame,
            on_unlock_event=lambda ev: self._sigUnlockEvent.emit(ev),
        )
        self._sigSnapshot.connect(self._handle_snapshot)
        self._sigGesture.connect(self._handle_gesture)
        self._sigPreview.connect(self._handle_preview)
        self._sigDwellAbort.connect(self._handle_dwell_abort)
        self._sigUnlockEvent.connect(self._handle_unlock_event)
        self._sigDownloadProgress.connect(self._handle_download_progress)
        self._sigDownloadDone.connect(self._handle_download_done)

        if not self._onboarding_done:
            self._onboarding_open = True
            self._onboarding_step = 0

        self._apply_tracker_settings()
        self._enter_screen("home")

    def _phrases_path_for(self, lang: str) -> Path:
        return self.data_dir / ("phrases.json" if lang == DEFAULT_LOCALE else f"phrases_{lang}.json")

    def _learned_path_for(self, lang: str) -> Path:
        return self.data_dir / ("learned_words.json" if lang == DEFAULT_LOCALE else f"learned_words_{lang}.json")

    def _base_speakables(self) -> list[str]:
        yn = self.i18n.current.yesno
        return [
            yn.get("yes_speak", "Sim"),
            yn.get("no_speak", "Não"),
            self.i18n.t("emergency_alert_text"),
        ]

    def _keyboard_labels(self) -> dict[str, str]:
        return {
            "space": self.i18n.t("kb_space"),
            "speak_phrase": self.i18n.t("kb_speak_phrase"),
            "backspace": self.i18n.t("kb_backspace"),
            "home": self.i18n.t("kb_home"),
            "home_sub": self.i18n.t("kb_home_sub"),
            "words_badge": self.i18n.t("kb_words_badge"),
            "actions_badge": self.i18n.t("kb_actions_badge"),
        }

    def _rebuild_cal_steps(self, quick: bool) -> None:
        self._cal_quick_mode = quick
        if quick:
            self._cal_steps = [
                (
                    "quick_center",
                    self.i18n.t("cal_quick_center_title"),
                    self.i18n.t("cal_quick_center_inst"),
                    0.50,
                    0.50,
                )
            ]
        else:
            self._cal_steps = [
                ("center", self.i18n.t("cal_step_center_title"), self.i18n.t("cal_step_center_inst"), 0.50, 0.50),
                ("left", self.i18n.t("cal_step_left_title"), self.i18n.t("cal_step_left_inst"), 0.08, 0.50),
                ("right", self.i18n.t("cal_step_right_title"), self.i18n.t("cal_step_right_inst"), 0.92, 0.50),
                ("up", self.i18n.t("cal_step_up_title"), self.i18n.t("cal_step_up_inst"), 0.50, 0.08),
                ("blink", self.i18n.t("cal_step_blink_title"), self.i18n.t("cal_step_blink_inst"), 0.50, 0.50),
            ]

    def attach_window(self, win: QQuickWindow) -> None:
        self._window = win

    def start(self) -> None:
        self.tracker.start()
        self.tts.prewarm_background(self.phrases.all_speakable_texts())
        self._check_battery()
        self._health_timer.start()
        self._update_scan_timer()

    def shutdown(self) -> None:
        self._download_cancel_event.set()
        self._scan_timer.stop()
        self._cal_timer.stop()
        self._rec_timer.stop()
        self._health_timer.stop()
        if self.recorder.active:
            self.recorder.stop()
        self.recorder.stop_voice_feedback()
        self.tracker.stop()
        self.tts.stop()

    def _check_battery(self) -> None:
        info = read_battery_status()
        if info is None:
            return
        pct, discharging = info
        low = discharging and (pct <= 25)
        if pct != self._battery_pct or low != self._battery_low:
            self._battery_pct = pct
            self._battery_low = low
            self.settingsChanged.emit()

    def _on_health_tick(self) -> None:
        self._health_ticks += 1
        if self._health_ticks % 30 == 0:
            self._check_battery()
        if self._snap.face_detected or self._overlay_blocks_gaze() or self._cal_active:
            self._face_lost_ticks = 0
            if self._face_lost_alert:
                self._face_lost_alert = False
                self.gazeUpdated.emit()
        else:
            self._face_lost_ticks += 1
            if self._face_lost_ticks >= 8 and not self._face_lost_alert:
                self._face_lost_alert = True
                self.gazeUpdated.emit()

    def _capture_snapshot_deferred(self, reason: str) -> None:
        if not self.recorder.active or self._window is None:
            return
        QTimer.singleShot(80, lambda: self._do_snapshot(reason))

    def _do_snapshot(self, reason: str) -> None:
        if self.recorder.active and self._window is not None:
            try:
                img = self._window.grabWindow()
                self.recorder.save_snapshot(img, reason)
            except Exception:
                pass

    # ---------- Settings persistence ----------

    def _load_settings(self) -> None:
        if self.settings_path.exists():
            try:
                d = json.loads(self.settings_path.read_text(encoding="utf-8"))
                self._language = str(d.get("language", self._language))
                self._patient_name = str(d.get("patient_name", self._patient_name)).strip()[:40]
                self._voice_name = str(d.get("voice_name", self._voice_name))
                self._speech_speed = max(0.70, min(1.40, float(d.get("speech_speed", self._speech_speed))))
                self._phrase_preset = str(d.get("phrase_preset", self._phrase_preset))
                self._control_mode = d.get("control_mode", self._control_mode)
                self._scan_trigger = d.get("scan_trigger", self._scan_trigger)
                self._scan_interval_ms = int(d.get("scan_interval_ms", self._scan_interval_ms))
                self._dwell_ms = int(d.get("dwell_ms", self._dwell_ms))
                self._sensitivity = d.get("sensitivity", self._sensitivity)
                raw_unlock = str(d.get("unlock_mode", self._unlock_mode))
                if raw_unlock in ("blink_or_other", "neutral", "double_blink"):
                    self._unlock_mode = raw_unlock
                self._double_blink_window_ms = max(
                    800, min(2200, int(d.get("double_blink_window_ms", self._double_blink_window_ms)))
                )
                self._sound_cues = bool(d.get("sound_cues", self._sound_cues))
                self._camera_index = int(d.get("camera_index", self._camera_index))
                self._record_webcam = bool(d.get("record_webcam", self._record_webcam))
                self._onboarding_done = bool(d.get("onboarding_done", True))
            except Exception:
                pass

    def _save_settings(self) -> None:
        data = {
            "language": self._language,
            "patient_name": self._patient_name,
            "voice_name": self._voice_name,
            "speech_speed": self._speech_speed,
            "phrase_preset": self._phrase_preset,
            "control_mode": self._control_mode,
            "scan_trigger": self._scan_trigger,
            "scan_interval_ms": self._scan_interval_ms,
            "dwell_ms": self._dwell_ms,
            "sensitivity": self._sensitivity,
            "unlock_mode": self._unlock_mode,
            "double_blink_window_ms": self._double_blink_window_ms,
            "sound_cues": self._sound_cues,
            "camera_index": self._camera_index,
            "record_webcam": self._record_webcam,
            "onboarding_done": self._onboarding_done,
        }
        self.settings_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _overlay_blocks_gaze(self) -> bool:
        return (
            self._paused
            or self._caregiver_open
            or self._position_open
            or self._history_open
            or self._feedback_open
            or self._onboarding_open
            or self._wizard_stage in ("intro", "position", "feedback")
        )

    def _apply_tracker_settings(self) -> None:
        self.tracker.dwell_ms = self._dwell_ms
        self.tracker.up_dwell_ms = max(850, self._dwell_ms + 150)
        self.tracker.paused = self._overlay_blocks_gaze()
        self.tracker.preview_enabled = (
            self._caregiver_open
            or self._cal_active
            or self._position_open
            or (self._onboarding_open and self._onboarding_step == 2)
            or self._wizard_stage == "position"
        )
        self.tracker.raw_frame_enabled = self.recorder.active and self._record_webcam
        self.tracker.enable_blink = (self._control_mode == "autoscan" and self._scan_trigger == "blink")
        self.tracker.unlock_mode = self._unlock_mode
        self.tracker.double_blink_window_ms = self._double_blink_window_ms

        if self._sensitivity == "alta":
            self.tracker.threshold_x = 0.40
            self.tracker.threshold_y = 0.44
            self.tracker.threshold_blink = 0.58
        elif self._sensitivity == "baixa":
            self.tracker.threshold_x = 0.64
            self.tracker.threshold_y = 0.66
            self.tracker.threshold_blink = 0.74
        else:
            self.tracker.threshold_x = 0.50
            self.tracker.threshold_y = 0.54
            self.tracker.threshold_blink = 0.65

    def _update_scan_timer(self) -> None:
        if self._control_mode == "autoscan" and not self._overlay_blocks_gaze() and not self._cal_active:
            self._scan_timer.setInterval(self._scan_interval_ms)
            if not self._scan_timer.isActive():
                self._scan_timer.start()
        else:
            self._scan_timer.stop()

    # ---------- Worker thread slots ----------

    @Slot(object)
    def _handle_snapshot(self, snap: GazeSnapshot) -> None:
        self._snap = snap
        if self.recorder.active:
            self.recorder.log_gaze_sample(
                {
                    "face": snap.face_detected,
                    "nx": round(snap.norm_x, 3),
                    "ny": round(snap.norm_y, 3),
                    "ear": round(snap.raw_ear, 3),
                    "nb": round(snap.norm_blink, 3),
                    "yaw": round(snap.head_yaw, 1),
                    "dir": snap.direction,
                    "prog": round(snap.dwell_progress, 2),
                    "locked": snap.awaiting_unlock,
                    "screen": self._screen,
                }
            )
        self.gazeUpdated.emit()

    @Slot(object)
    def _handle_preview(self, bgr: np.ndarray) -> None:
        self.preview_provider.update_frame(bgr)
        self._preview_seq += 1
        self.previewFrameReady.emit()

    @Slot(str, float)
    def _handle_dwell_abort(self, direction: str, peak: float) -> None:
        if self.recorder.active:
            if self._mission_active:
                self._mission_aborts += 1
            self.recorder.log_event(
                "dwell_abort",
                {"direction": direction, "peak": peak, "screen": self._screen, "mission": self._current_mission_id()},
            )

    @Slot(str)
    def _handle_unlock_event(self, event: str) -> None:
        if self._cal_active or self._overlay_blocks_gaze():
            return
        if self.recorder.active:
            self.recorder.log_event(f"unlock_{event}", {"screen": self._screen})
        if self._sound_cues:
            if event == "blink1":
                self.tts.play_tick_cue()
            elif event == "unlocked":
                self.tts.play_unlock_cue()

    @Slot(str)
    def _handle_gesture(self, gesture: str) -> None:
        if self._cal_active or self._overlay_blocks_gaze():
            return
        if self.recorder.active:
            if self._mission_active:
                self._mission_gestures += 1
            self.recorder.log_event(
                "gesture",
                {
                    "gesture": gesture,
                    "screen": self._screen,
                    "depth": self.splitDepth,
                    "mission": self._current_mission_id(),
                },
            )
        if self._control_mode == "autoscan":
            if gesture == self._scan_trigger:
                self._activate_current_scan_slot()
        elif self._control_mode == "navigate":
            if gesture == "left":
                self._nav_move(-1)
            elif gesture == "right":
                self._nav_move(+1)
            elif gesture == "up":
                self._nav_confirm()
        else:
            if gesture in ("left", "right"):
                self._pick_half(gesture)
            elif gesture == "up":
                self._handle_up_action()

    # ---------- Screen & AAC logic ----------

    def _items_for_screen(self, screen: str) -> list[dict[str, Any]]:
        pack = self.i18n.current
        if screen == "home":
            return [dict(it) for it in pack.home_items]
        if screen == "yesno":
            yn = pack.yesno
            return [
                {
                    "id": "yes",
                    "label": yn.get("yes_label", "SIM"),
                    "speak": yn.get("yes_speak", "Sim"),
                    "accent": "#22c55e",
                    "is_alert": False,
                    "opens_menu": "",
                },
                {
                    "id": "no",
                    "label": yn.get("no_label", "NÃO"),
                    "speak": yn.get("no_speak", "Não"),
                    "accent": "#ef4444",
                    "is_alert": False,
                    "opens_menu": "",
                },
            ]
        cards = self.phrases.by_category(screen)
        items = [
            {
                "id": c.id,
                "label": c.label,
                "speak": c.speak,
                "accent": c.accent,
                "is_alert": c.is_alert,
                "opens_menu": c.opens_menu,
            }
            for c in cards
        ]
        # Persistent eye-gaze Repeat Last Phrase card inside Conversation
        if screen == "conversa":
            preview = (
                f"“{self._last_real_spoken[:42]}”"
                if self._last_real_spoken
                else self.i18n.t("repeat_card_empty")
            )
            items.append(
                {
                    "id": "_repeat_last",
                    "label": self.i18n.t("repeat_card_label"),
                    "subtitle": preview,
                    "accent": "#22c55e",
                    "repeat_last": True,
                }
            )
        # Keep symmetric 4+4 grid on 8-card screens (INÍCIO is already 1 look UP); add INÍCIO card on smaller screens
        if len(items) < 8:
            items.append(
                {
                    "id": "_go_home",
                    "label": self.i18n.t("go_home_card_label"),
                    "subtitle": self.i18n.t("go_home_card_sub"),
                    "accent": "#64748b",
                    "screen": "home",
                }
            )
        return items

    def _enter_screen(self, screen: str) -> None:
        self._screen = screen
        self._nav_index = 0
        self._scan_slot = 0
        if screen == "keyboard":
            self.keyboard.reset_to_root()
            self._split_stack = []
        else:
            self._split_stack = [self._items_for_screen(screen)]
        if self.recorder.active:
            self.recorder.log_event("screen", {"screen": screen, "mission": self._current_mission_id()})
            self._capture_snapshot_deferred(f"screen_{screen}")
        self.boardChanged.emit()
        self._check_mission_progress(event="screen", payload=screen)

    def _current_pool(self) -> list[dict[str, Any]]:
        return self._split_stack[-1] if self._split_stack else []

    def _split_pool(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        if self._screen == "keyboard":
            return self.keyboard.get_halves()
        pool = self._current_pool()
        if not pool:
            return [], []
        mid = (len(pool) + 1) // 2
        return pool[:mid], pool[mid:]

    def _execute_item(self, item: dict[str, Any]) -> None:
        if item.get("repeat_last"):
            self.repeatLastPhrase()
            self._split_stack = [self._items_for_screen(self._screen)]
            self._scan_slot = 0
            self.boardChanged.emit()
            return

        if "screen" in item and item["screen"]:
            if self._sound_cues:
                self.tts.play_select_cue()
            self._enter_screen(item["screen"])
            return

        if item.get("opens_menu"):
            if self._sound_cues:
                self.tts.play_select_cue()
            self._enter_screen(item["opens_menu"])
            return

        spoken = item.get("speak", "")
        is_alert = bool(item.get("is_alert", False))
        accent = item.get("accent", "#38bdf8")

        if spoken:
            self._record_and_speak(spoken, accent=accent, is_alert=is_alert)

        if self._screen == "yesno":
            self._scan_slot = 0
            self.boardChanged.emit()
        else:
            if self._screen in ("dor", "temperatura"):
                self._enter_screen("urgente")
            else:
                self._split_stack = [self._items_for_screen(self._screen)]
                self._scan_slot = 0
                self.boardChanged.emit()

    def _record_and_speak(self, text: str, accent: str = "#22c55e", is_alert: bool = False) -> None:
        self._last_real_spoken = text
        self._last_real_spoken_alert = is_alert
        self._last_spoken = text
        self._last_spoken_accent = "#ef4444" if is_alert else accent
        ts = datetime.now().strftime("%H:%M")
        self._history.insert(0, {"time": ts, "text": text, "alert": "1" if is_alert else "0"})
        self._history = self._history[:20]
        if is_alert:
            self.tts.play_alert(text)
        else:
            self.tts.speak(text)
        if self.recorder.active:
            self.recorder.log_event(
                "spoken",
                {"text": text, "alert": is_alert, "screen": self._screen, "mission": self._current_mission_id()},
            )
            self._capture_snapshot_deferred("spoken")
        self.speechChanged.emit()
        self.toastRequested.emit(text, self._last_spoken_accent)
        self._check_mission_progress(event="spoken", payload=text)

    def _pick_half(self, side: str) -> None:
        if self._screen == "keyboard":
            event, payload = self.keyboard.pick_side(side)
            if event == "home":
                if self._sound_cues:
                    self.tts.play_select_cue()
                self._enter_screen("home")
                return
            elif event == "speak" and payload:
                self._record_and_speak(payload, accent="#22c55e")
            else:
                if self._sound_cues:
                    self.tts.play_select_cue()
                if self.recorder.active:
                    if event in ("typed", "backspace"):
                        self.recorder.log_event(event, {"value": payload, "text": self.keyboard.text})
                    self._capture_snapshot_deferred(f"kb_{side}_{event}")
            self._scan_slot = 0
            self.boardChanged.emit()
            return

        left, right = self._split_pool()
        chosen = left if side == "left" else right
        if not chosen:
            return
        if len(chosen) == 1:
            self._execute_item(chosen[0])
        else:
            if self._sound_cues:
                self.tts.play_select_cue()
            self._split_stack.append(chosen)
            self._scan_slot = 0
            if self.recorder.active:
                self._capture_snapshot_deferred(f"split_{side}")
            self.boardChanged.emit()

    def _handle_up_action(self) -> None:
        if self._sound_cues:
            self.tts.play_tick_cue()
        if self._screen == "keyboard":
            res = self.keyboard.undo()
            if res == "exit_keyboard":
                self._enter_screen("home")
            else:
                if res == "finish_menu" and self.keyboard.text.strip():
                    self.tts.prewarm_phrase_async(self.keyboard.text.strip())
                if self.recorder.active:
                    self._capture_snapshot_deferred("kb_back")
                self.boardChanged.emit()
            return

        if len(self._split_stack) > 1:
            self._split_stack.pop()
            self._scan_slot = 0
            self.boardChanged.emit()
            return

        if self._screen == "home":
            # Do NOT hijack look-UP on Home (prevents accidental jumps while reading the top of the screen!)
            return
        elif self._screen in ("dor", "temperatura"):
            self._enter_screen("urgente")
        else:
            self._enter_screen("home")

    # ---------- Navigate mode ----------

    def _nav_items_count(self) -> int:
        if self._screen == "keyboard":
            return 3
        return len(self._current_pool())

    def _nav_move(self, delta: int) -> None:
        count = max(self._nav_items_count(), 1)
        self._nav_index = (self._nav_index + delta) % count
        if self._sound_cues:
            self.tts.play_tick_cue()
        self.boardChanged.emit()

    def _nav_confirm(self) -> None:
        if self._screen == "keyboard":
            if self._nav_index == 0:
                self._pick_half("left")
            elif self._nav_index == 1:
                self._pick_half("right")
            else:
                self._handle_up_action()
            self._nav_index = 0
            self.boardChanged.emit()
            return

        pool = self._current_pool()
        if self._nav_index < len(pool):
            self._execute_item(pool[self._nav_index])

    # ---------- Auto-scan mode ----------

    def _on_scan_tick(self) -> None:
        self._scan_slot = (self._scan_slot + 1) % 3
        self.boardChanged.emit()

    def _activate_current_scan_slot(self) -> None:
        if self._scan_slot == 0:
            self._pick_half("left")
        elif self._scan_slot == 1:
            self._pick_half("right")
        else:
            self._handle_up_action()
        self._scan_slot = 0
        self._scan_timer.start(self._scan_interval_ms + 400)
        self.boardChanged.emit()

    # ---------- Guided UX Test Missions & Session Recording ----------

    def _missions(self) -> list[dict[str, str]]:
        return self.i18n.current.missions

    def _current_mission_id(self) -> str:
        missions = self._missions()
        if self._mission_active and 0 <= self._mission_idx < len(missions):
            return missions[self._mission_idx]["id"]
        return ""

    def _start_mission_step(self, idx: int) -> None:
        missions = self._missions()
        self._mission_idx = idx
        self._mission_start_t = self.recorder.elapsed_seconds
        self._mission_gestures = 0
        self._mission_aborts = 0
        m = missions[idx]
        self.recorder.log_event("mission_start", {"index": idx + 1, "id": m["id"], "instruction": m["instruction"]})
        self.sessionChanged.emit()

    def _complete_mission_step(self, skipped: bool = False) -> None:
        if not self._mission_active:
            return
        missions = self._missions()
        m = missions[self._mission_idx]
        dur = round(max(0.0, self.recorder.elapsed_seconds - self._mission_start_t), 2)
        res_row = {
            "index": self._mission_idx + 1,
            "id": m["id"],
            "title": m["title"],
            "instruction": m["instruction"],
            "status": "skipped" if skipped else "ok",
            "duration_s": dur,
            "gestures": self._mission_gestures,
            "aborts": self._mission_aborts,
        }
        self._mission_results.append(res_row)
        self.recorder.log_event("mission_skipped" if skipped else "mission_complete", res_row)
        self._capture_snapshot_deferred(f"mission_{self._mission_idx + 1}_{'skip' if skipped else 'ok'}")

        if self._mission_idx + 1 < len(missions):
            if not skipped:
                self.toastRequested.emit(self.i18n.t("toast_mission_done", title=m["title"], dur=f"{dur:.1f}"), "#22c55e")
            self._start_mission_step(self._mission_idx + 1)
        else:
            self._mission_active = False
            self.toastRequested.emit(self.i18n.t("toast_all_missions_done"), "#22c55e")
            QTimer.singleShot(450, self._stop_recording_and_open_feedback)

    def _check_mission_progress(self, event: str, payload: str) -> None:
        if not self._mission_active or not self.recorder.active:
            return
        mid = self._current_mission_id()
        done = False
        yes_word = self.i18n.current.yesno.get("yes_speak", "sim").strip().lower()
        no_word = self.i18n.current.yesno.get("no_speak", "não").strip().lower()
        spoken_lo = payload.strip().lower()
        if mid == "m1_yes" and event == "spoken" and spoken_lo in (yes_word, "sim", "yes", "sí", "si"):
            done = True
        elif mid == "m2_no" and event == "spoken" and spoken_lo in (no_word, "não", "nao", "no"):
            done = True
        elif mid in ("m3_home_from_yesno", "m2_home_from_yesno") and event == "screen" and payload == "home":
            done = True
        elif mid in ("m4_urgente_care", "m3_aspirar") and event == "spoken" and self._screen in ("urgente", "temperatura"):
            done = True
        elif mid == "m5_pain_submenu" and event == "spoken" and self._screen == "dor":
            done = True
        elif mid == "m6_home_from_pain" and event == "screen" and payload == "home":
            done = True
        elif mid == "m7_conversa" and event == "spoken" and self._screen == "conversa":
            done = True
        elif mid in ("m8_type_word", "m9_type_second", "m4_type_speak") and event == "spoken" and self._screen == "keyboard":
            done = True
        elif mid in ("m10_home_end", "m5_home_end") and event == "screen" and payload == "home":
            done = True

        if done:
            self._complete_mission_step(skipped=False)

    @Slot()
    def skipMissionStep(self) -> None:
        if self._mission_active and self.recorder.active:
            self._complete_mission_step(skipped=True)

    def _stop_recording_and_open_feedback(self) -> None:
        if not self.recorder.active:
            return
        self._rec_timer.stop()
        self._mission_active = False
        self.recorder.stop()
        self._wizard_stage = "feedback"
        self._feedback_open = True
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.sessionChanged.emit()
        self.settingsChanged.emit()

    @Slot()
    def toggleRecording(self) -> None:
        if self.recorder.active:
            self._stop_recording_and_open_feedback()
        elif self._wizard_stage == "idle":
            self._caregiver_open = False
            self._position_open = False
            self._wizard_stage = "intro"
            self._mission_results = []
            self._apply_tracker_settings()
            self._update_scan_timer()
            self.sessionChanged.emit()
            self.settingsChanged.emit()
        else:
            self.cancelWizard()

    @Slot(str)
    def startWizardPositionStep(self, tester_name: str) -> None:
        self._wizard_tester = (tester_name or self.i18n.t("wizard_tester_patient")).strip()
        self.keyboard.clear_all()
        self._enter_screen("home")
        sdir = self.recorder.start(
            record_video=self._record_webcam,
            metadata={
                "type": "guided_wizard",
                "tester": self._wizard_tester,
                "language": self._language,
                "control_mode": self._control_mode,
                "unlock_mode": self._unlock_mode,
                "dwell_ms": self._dwell_ms,
                "sensitivity": self._sensitivity,
                "calibrated": self.tracker.calibration.calibrated,
                "camera_index": self._camera_index,
                "record_webcam": self._record_webcam,
            },
        )
        self._last_session_name = sdir.name
        self._has_voice_note = False
        self._voice_recording = False
        self._mission_results = []
        self._wizard_stage = "position"
        self.refreshCameras()
        self._rec_timer.start()
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.recorder.log_event("wizard_stage", {"stage": "position", "tester": self._wizard_tester})
        self.sessionChanged.emit()
        self.settingsChanged.emit()

    @Slot()
    def wizardGoToCalibration(self) -> None:
        self._wizard_stage = "calibrate"
        self.recorder.log_event("wizard_stage", {"stage": "calibrate"})
        self.startCalibration()
        self.sessionChanged.emit()

    @Slot()
    def wizardStartMissions(self) -> None:
        self._wizard_stage = "missions"
        self._enter_screen("home")
        self._mission_active = True
        self._start_mission_step(0)
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.recorder.log_event("wizard_stage", {"stage": "missions"})
        self._capture_snapshot_deferred("missions_start")
        self.sessionChanged.emit()
        self.settingsChanged.emit()
        self.toastRequested.emit(self.i18n.t("toast_mission_started"), "#38bdf8")

    @Slot()
    def cancelWizard(self) -> None:
        self._rec_timer.stop()
        self._cal_timer.stop()
        self._cal_active = False
        self._mission_active = False
        if self.recorder.active:
            self.recorder.stop()
        self.recorder.stop_voice_feedback()
        self._voice_recording = False
        self._feedback_open = False
        self._wizard_stage = "idle"
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.calibrationChanged.emit()
        self.sessionChanged.emit()
        self.settingsChanged.emit()

    @Slot()
    def markFriction(self) -> None:
        if not self.recorder.active:
            return
        idx = self.recorder.mark_friction(self._screen)
        self._capture_snapshot_deferred(f"friction_{idx}")
        self.sessionChanged.emit()
        self.toastRequested.emit(self.i18n.t("toast_friction_saved", idx=idx), "#f59e0b")

    @Slot()
    def toggleVoiceFeedback(self) -> None:
        if not self._voice_recording:
            ok = self.recorder.start_voice_feedback()
            self._voice_recording = ok
            if not ok:
                self.toastRequested.emit(self.i18n.t("toast_mic_error"), "#ef4444")
        else:
            self._has_voice_note = self.recorder.stop_voice_feedback()
            self._voice_recording = False
        self.sessionChanged.emit()

    @Slot(str, int, str)
    def submitFeedback(self, task: str, rating: int, notes: str) -> None:
        self._voice_recording = False
        self.recorder.save_feedback(task, rating, notes)
        self._feedback_open = False
        self._wizard_stage = "idle"
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.sessionChanged.emit()
        self.settingsChanged.emit()
        self.toastRequested.emit(self.i18n.t("toast_session_saved", name=self._last_session_name), "#22c55e")

    @Slot()
    def closeFeedback(self) -> None:
        self.recorder.stop_voice_feedback()
        self._voice_recording = False
        self._feedback_open = False
        self._wizard_stage = "idle"
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.sessionChanged.emit()
        self.settingsChanged.emit()

    @Slot(bool)
    def setRecordWebcam(self, enabled: bool) -> None:
        self._record_webcam = bool(enabled)
        self._save_settings()
        self._apply_tracker_settings()
        self.settingsChanged.emit()

    # ---------- First-Run Onboarding Wizard ----------

    @Slot()
    def openOnboarding(self) -> None:
        self._caregiver_open = False
        self._position_open = False
        self._history_open = False
        self._onboarding_open = True
        self._onboarding_step = 0
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()

    @Slot(int)
    def setOnboardingStep(self, step: int) -> None:
        self._onboarding_step = max(0, min(3, int(step)))
        if self._onboarding_step == 2:
            self.refreshCameras()
        self._apply_tracker_settings()
        self.settingsChanged.emit()

    @Slot(str)
    def finishOnboarding(self, action: str = "") -> None:
        self._onboarding_open = False
        self._onboarding_done = True
        self._save_settings()
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()
        if action == "full_cal":
            self.startCalibration()
        elif action == "quick_center":
            self.startQuickCenterCalibration()

    # ---------- In-App Model & Voice Downloader ----------

    def _start_download_worker(self, target_fn, voice_id: str = "") -> None:
        if self._downloading_models:
            return
        self._downloading_models = True
        self._download_progress = 0.0
        self._download_status = self.i18n.t("downloading_status", item="...", pct=0)
        self._download_cancel_event.clear()
        self.downloadChanged.emit()

        def _worker():
            try:
                def _cb(desc: str, _done: int, _total: int, overall: float) -> None:
                    self._sigDownloadProgress.emit(desc, overall)

                target_fn(_cb, self._download_cancel_event)
                self._sigDownloadDone.emit(True, "", voice_id)
            except DownloadCancelled:
                self._sigDownloadDone.emit(False, "cancelled", voice_id)
            except Exception as exc:
                self._sigDownloadDone.emit(False, str(exc), voice_id)

        threading.Thread(target=_worker, name="ModelDownloadWorker", daemon=True).start()

    @Slot(str, float)
    def _handle_download_progress(self, desc: str, frac: float) -> None:
        self._download_progress = max(0.0, min(1.0, float(frac)))
        pct = int(round(self._download_progress * 100))
        self._download_status = self.i18n.t("downloading_status", item=desc, pct=pct)
        self.downloadChanged.emit()

    @Slot(bool, str, str)
    def _handle_download_done(self, ok: bool, err: str, voice_id: str) -> None:
        self._downloading_models = False
        self._download_progress = 1.0 if ok else 0.0
        self._download_status = ""
        if ok:
            if voice_id:
                self._voice_name = voice_id
                self.tts.set_voice(voice_id)
                self._save_settings()
            self.tts.reload_models()
            if self._model_path.exists() and (not self.tracker._thread or not self.tracker._thread.is_alive()):
                self.tracker.restart()
            self.tts.prewarm_background(self.phrases.all_speakable_texts())
            self.toastRequested.emit(self.i18n.t("download_complete_toast"), "#22c55e")
        elif err and err != "cancelled":
            self.toastRequested.emit(self.i18n.t("download_failed_toast", err=err), "#ef4444")
        self.downloadChanged.emit()
        self.settingsChanged.emit()
        self.gazeUpdated.emit()

    @Slot()
    def downloadCoreModels(self) -> None:
        lang = self._language
        self._start_download_worker(
            lambda cb, cancel: download_language_bundle(
                lang, self.models_dir, include_tracker=True, progress_cb=cb, cancel_event=cancel, quiet=True
            )
        )

    @Slot(str)
    def downloadVoice(self, voice_id: str) -> None:
        vid = (voice_id or "").strip()
        if not vid:
            # Pick first downloadable voice for active language
            for v in self.tts.available_voices():
                if v.get("downloadable") and not v.get("installed"):
                    vid = str(v["id"])
                    break
        if not vid:
            return
        self._start_download_worker(
            lambda cb, cancel: download_voice_assets(
                vid, self.models_dir, progress_cb=cb, cancel_event=cancel, quiet=True
            ),
            voice_id=vid,
        )

    @Slot()
    def cancelDownload(self) -> None:
        self._download_cancel_event.set()

    # ---------- Positioning Assistant & Multi-Camera ----------

    @Slot(bool)
    def setPositionOpen(self, opened: bool) -> None:
        self._position_open = opened
        if opened:
            self._caregiver_open = False
            self.refreshCameras()
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()

    @Slot()
    def refreshCameras(self) -> None:
        def _scan():
            cams = list_cameras()
            self._cameras = cams
            self.settingsChanged.emit()

        threading.Thread(target=_scan, daemon=True).start()

    @Slot(int)
    def selectCamera(self, index: int) -> None:
        self._camera_index = int(index)
        self._save_settings()
        self.tracker.set_camera_index(self._camera_index)
        self.settingsChanged.emit()
        self.toastRequested.emit(self.i18n.t("toast_switching_cam", cam=camera_label(self._camera_index)), "#38bdf8")

    # ---------- Guided Calibration (Full 15s + Quick Center 3s) ----------

    @Slot()
    def startCalibration(self) -> None:
        self._caregiver_open = False
        self._position_open = False
        self._onboarding_open = False
        self._rebuild_cal_steps(quick=False)
        self._cal_active = True
        self._cal_step_index = 0
        self._begin_cal_step()
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()
        self.calibrationChanged.emit()

    @Slot()
    def startQuickCenterCalibration(self) -> None:
        self._caregiver_open = False
        self._position_open = False
        self._onboarding_open = False
        self._rebuild_cal_steps(quick=True)
        self._cal_active = True
        self._cal_step_index = 0
        self._begin_cal_step()
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()
        self.calibrationChanged.emit()

    def _begin_cal_step(self) -> None:
        target = self._cal_steps[self._cal_step_index][0]
        self._cal_countdown = 3.0 if self._cal_quick_mode else 3.2
        self._cal_capturing = False
        self.tracker.start_calibration_step(target)
        self._cal_timer.start()
        self.calibrationChanged.emit()

    def _on_cal_tick(self) -> None:
        self._cal_countdown = max(0.0, self._cal_countdown - 0.1)
        if self._cal_countdown <= 2.2 and not self._cal_capturing:
            self._cal_capturing = True
            target = self._cal_steps[self._cal_step_index][0]
            self.tracker.start_calibration_step(target)
        if self._cal_countdown <= 0.0:
            self._cal_timer.stop()
            ok, _ = self.tracker.finish_calibration_step()
            if self._sound_cues:
                self.tts.play_select_cue()
            is_optional = (not self._cal_quick_mode) and (self._cal_step_index == 4)
            if not ok and not is_optional:
                self.toastRequested.emit(self.i18n.t("cal_no_face_retry"), "#f59e0b")
                self._begin_cal_step()
                return
            self._advance_cal_step()
            return
        self.calibrationChanged.emit()

    def _advance_cal_step(self) -> None:
        if self._cal_step_index + 1 < len(self._cal_steps):
            self._cal_step_index += 1
            self._begin_cal_step()
        else:
            self._finish_calibration(saved=True)

    @Slot()
    def skipCalibrationStep(self) -> None:
        if not self._cal_active:
            return
        self._cal_timer.stop()
        self.tracker.finish_calibration_step()
        self._advance_cal_step()

    @Slot()
    def cancelCalibration(self) -> None:
        self._finish_calibration(saved=False)

    def _finish_calibration(self, saved: bool) -> None:
        self._cal_timer.stop()
        was_quick = self._cal_quick_mode
        self._cal_active = False
        self._cal_quick_mode = False
        self._rebuild_cal_steps(quick=False)
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.calibrationChanged.emit()
        if saved:
            toast_key = "cal_center_saved_toast" if was_quick else "cal_saved_toast"
            self.toastRequested.emit(self.i18n.t(toast_key), "#22c55e")
        if self._wizard_stage == "calibrate":
            self.wizardStartMissions()

    @Slot()
    def resetCalibration(self) -> None:
        self.tracker.reset_calibration()
        self.calibrationChanged.emit()
        self.toastRequested.emit(self.i18n.t("cal_reset_toast"), "#38bdf8")

    # ---------- Caregiver, Language, Speech & Phrase Slots ----------

    @Slot(str)
    def triggerAction(self, action: str) -> None:
        if action in ("left", "right"):
            if self._control_mode == "navigate":
                self._nav_move(-1 if action == "left" else 1)
            else:
                self._pick_half(action)
        elif action == "up":
            if self._control_mode == "navigate":
                self._nav_confirm()
            else:
                self._handle_up_action()
        elif action == "scan_select":
            self._activate_current_scan_slot()

    @Slot(str)
    def openScreen(self, screen: str) -> None:
        self._enter_screen(screen)

    @Slot()
    def goHome(self) -> None:
        self._enter_screen("home")

    @Slot()
    def repeatLastPhrase(self) -> None:
        if not self._last_real_spoken:
            return
        self._record_and_speak(
            self._last_real_spoken,
            accent=self._last_spoken_accent,
            is_alert=self._last_real_spoken_alert,
        )

    @Slot(str)
    def speakHistoryItem(self, text: str) -> None:
        clean = (text or "").strip()
        if clean:
            self._record_and_speak(clean, accent="#38bdf8", is_alert=False)
            if self._screen == "conversa":
                self._split_stack = [self._items_for_screen("conversa")]
                self.boardChanged.emit()

    @Slot()
    def speakTypedText(self) -> None:
        txt = self.keyboard.text.strip()
        if txt:
            self.keyboard.remember_sentence(txt)
            self.keyboard.clear_all()
            self._record_and_speak(txt, accent="#22c55e")
            self.boardChanged.emit()

    @Slot()
    def clearTypedText(self) -> None:
        self.keyboard.clear_all()
        self.boardChanged.emit()

    @Slot()
    def togglePause(self) -> None:
        self._paused = not self._paused
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()

    @Slot(bool)
    def setCaregiverOpen(self, opened: bool) -> None:
        self._caregiver_open = opened
        if opened:
            self._position_open = False
            self._history_open = False
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()

    @Slot(bool)
    def setHistoryOpen(self, opened: bool) -> None:
        self._history_open = opened
        if opened:
            self._caregiver_open = False
            self._position_open = False
        self._apply_tracker_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()

    @Slot(str)
    def setLanguage(self, code: str) -> None:
        if not self.i18n.set_language(code):
            return
        self._language = self.i18n.code
        pack = self.i18n.current
        self._rebuild_cal_steps(quick=self._cal_quick_mode)

        self.phrases.set_language_config(
            path=self._phrases_path_for(self._language),
            presets=pack.presets,
            default_preset=self._phrase_preset,
            base_speakables=self._base_speakables(),
        )
        self.keyboard.set_language_config(
            learned_path=self._learned_path_for(self._language),
            alphabet_left=pack.alphabet_left,
            alphabet_right=pack.alphabet_right,
            base_words=pack.base_words,
            labels=self._keyboard_labels(),
        )
        self._voice_name = self.tts.set_language(
            self._language,
            pack.espeak_voice,
            preferred_voice=self._voice_name,
            locale_voices=pack.default_voices,
        )
        if not self._last_real_spoken:
            self._last_spoken = self.i18n.t("initial_last_spoken")

        self._save_settings()
        self._enter_screen(self._screen)
        self.tts.prewarm_background(self.phrases.all_speakable_texts())

        self.settingsChanged.emit()
        self.speechChanged.emit()
        self.calibrationChanged.emit()
        self.sessionChanged.emit()
        self.phrasesChanged.emit()
        self.downloadChanged.emit()
        self.gazeUpdated.emit()
        self.toastRequested.emit(self.i18n.t("toast_language_changed", lang=pack.name), "#38bdf8")

    @Slot(str)
    def applyComfortPreset(self, preset: str) -> None:
        if preset == "tired":
            self._dwell_ms = 1050
            self._sensitivity = "alta"
            msg = self.i18n.t("comfort_tired_toast")
        else:
            self._dwell_ms = 750
            self._sensitivity = "media"
            msg = self.i18n.t("comfort_normal_toast")
        self._save_settings()
        self._apply_tracker_settings()
        self.settingsChanged.emit()
        self.toastRequested.emit(msg, "#38bdf8")

    @Slot(str)
    def setControlMode(self, mode: str) -> None:
        if mode in ("halves", "navigate", "autoscan"):
            self._control_mode = mode
            self._nav_index = 0
            self._scan_slot = 0
            self._save_settings()
            self._apply_tracker_settings()
            self._update_scan_timer()
            self.settingsChanged.emit()
            self.boardChanged.emit()

    @Slot(str)
    def setScanTrigger(self, trigger: str) -> None:
        if trigger in ("up", "left", "right", "blink"):
            self._scan_trigger = trigger
            self._save_settings()
            self._apply_tracker_settings()
            self.settingsChanged.emit()

    @Slot(int)
    def setDwellMs(self, ms: int) -> None:
        self._dwell_ms = max(400, min(1800, int(ms)))
        self._save_settings()
        self._apply_tracker_settings()
        self.settingsChanged.emit()

    @Slot(int)
    def setScanIntervalMs(self, ms: int) -> None:
        self._scan_interval_ms = max(1000, min(4000, int(ms)))
        self._save_settings()
        self._update_scan_timer()
        self.settingsChanged.emit()

    @Slot(str)
    def setSensitivity(self, level: str) -> None:
        if level in ("alta", "media", "baixa"):
            self._sensitivity = level
            self._save_settings()
            self._apply_tracker_settings()
            self.settingsChanged.emit()

    @Slot(str)
    def setUnlockMode(self, mode: str) -> None:
        if mode in ("blink_or_other", "neutral", "double_blink"):
            self._unlock_mode = mode
            self.tracker.reset_unlock_state()
            self._snap.awaiting_unlock = False
            self._snap.unlock_blinks = 0
            self._save_settings()
            self._apply_tracker_settings()
            self.settingsChanged.emit()
            self.gazeUpdated.emit()

    @Slot(int)
    def setDoubleBlinkWindowMs(self, ms: int) -> None:
        self._double_blink_window_ms = max(800, min(2200, int(ms)))
        self._save_settings()
        self._apply_tracker_settings()
        self.settingsChanged.emit()

    @Slot()
    def unlockSelection(self) -> None:
        self.tracker.reset_unlock_state()
        self._snap.awaiting_unlock = False
        self._snap.unlock_blinks = 0
        self.gazeUpdated.emit()

    @Slot(bool)
    def setSoundCues(self, enabled: bool) -> None:
        self._sound_cues = bool(enabled)
        self._save_settings()
        self.settingsChanged.emit()

    @Slot(str)
    def setPatientName(self, name: str) -> None:
        clean = name.strip()[:40]
        if clean != self._patient_name:
            self._patient_name = clean
            self._save_settings()
            self.settingsChanged.emit()

    @Slot(str)
    def setVoiceName(self, voice: str) -> None:
        clean = (voice or "").strip()
        if not clean:
            return
        voices = self.tts.available_voices()
        meta = next((v for v in voices if v["id"] == clean), None)
        if meta and not meta.get("installed") and meta.get("downloadable"):
            # Clicking an uninstalled downloadable voice starts downloading it!
            self.downloadVoice(clean)
            return
        if clean != self._voice_name:
            self._voice_name = clean
            self.tts.set_voice(clean)
            self._save_settings()
            self.settingsChanged.emit()
            self.downloadChanged.emit()
            self.tts.prewarm_background(self.phrases.all_speakable_texts())
            label = str(meta["label"]) if meta else clean
            self.toastRequested.emit(self.i18n.t("toast_voice_changed", voice=label), "#38bdf8")

    @Slot(float)
    def setSpeechSpeed(self, speed: float) -> None:
        clamped = round(max(0.70, min(1.40, float(speed))), 2)
        if clamped != self._speech_speed:
            self._speech_speed = clamped
            self.tts.set_speed(clamped)
            self._save_settings()
            self.settingsChanged.emit()

    @Slot(str)
    def applyPhrasePreset(self, preset_id: str) -> None:
        if self.phrases.apply_preset(preset_id):
            self._phrase_preset = preset_id
            self._save_settings()
            self._enter_screen(self._screen)
            self.tts.prewarm_background(self.phrases.all_speakable_texts())
            self.settingsChanged.emit()
            self.phrasesChanged.emit()
            label = next((p["label"] for p in self.i18n.current.presets_meta if p["id"] == preset_id), preset_id)
            self.toastRequested.emit(self.i18n.t("toast_preset_updated", label=label), "#22c55e")

    @Slot(str)
    def setManagePhrasesCategory(self, category: str) -> None:
        if category in ("conversa", "urgente", "dor", "temperatura"):
            self._manage_phrases_cat = category
            self.phrasesChanged.emit()

    @Slot(str, str, str)
    def addCustomPhrase(self, label: str, speak: str, category: str) -> None:
        cat = category or "conversa"
        card = self.phrases.add_custom_phrase(label, speak, cat)
        if card is None:
            return
        self.tts.prewarm_background([card.speak])
        if self._screen == cat:
            self._enter_screen(self._screen)
        else:
            self.boardChanged.emit()
        self.phrasesChanged.emit()
        self.toastRequested.emit(self.i18n.t("toast_phrase_added", label=card.label), "#22c55e")

    @Slot(str, str, str, str)
    def updatePhrase(self, card_id: str, label: str, speak: str, category: str) -> None:
        if self.phrases.update_phrase(card_id, label, speak, category or None):
            self.tts.prewarm_background([speak])
            self._enter_screen(self._screen)
            self.phrasesChanged.emit()
            self.toastRequested.emit(self.i18n.t("toast_phrase_updated", label=label.strip().upper()), "#22c55e")

    @Slot(str)
    def deletePhrase(self, card_id: str) -> None:
        if self.phrases.delete_phrase(card_id):
            self._enter_screen(self._screen)
            self.phrasesChanged.emit()
            self.toastRequested.emit(self.i18n.t("toast_phrase_deleted"), "#f59e0b")

    @Slot(str)
    def exportPhrases(self, dest_url_or_path: str = "") -> None:
        if dest_url_or_path.strip():
            dest = _resolve_local_path(dest_url_or_path)
            if dest.suffix.lower() != ".json":
                dest = dest.with_suffix(".json")
        else:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = self.data_dir / "exports" / f"phrases_{self._language}_{ts}.json"
        try:
            saved = self.phrases.export_to_json(dest)
            self.toastRequested.emit(self.i18n.t("toast_phrases_exported", path=str(saved)), "#22c55e")
        except Exception as exc:
            self.toastRequested.emit(str(exc), "#ef4444")

    @Slot(str, bool)
    def importPhrases(self, src_url_or_path: str, merge: bool = False) -> None:
        src = _resolve_local_path(src_url_or_path)
        try:
            count = self.phrases.import_from_json(src, merge=merge)
            self._enter_screen(self._screen)
            self.phrasesChanged.emit()
            self.tts.prewarm_background(self.phrases.all_speakable_texts())
            self.toastRequested.emit(self.i18n.t("toast_phrases_imported", count=count), "#22c55e")
        except Exception:
            self.toastRequested.emit(self.i18n.t("toast_phrases_import_err"), "#ef4444")

    @Slot(str)
    def testSpeak(self, text: str) -> None:
        clean = (text or "").strip() or self.i18n.t("test_voice_sample")
        self.tts.speak(clean)

    @Slot()
    def triggerEmergencyAlert(self) -> None:
        self._record_and_speak(self.i18n.t("emergency_alert_text"), accent="#ef4444", is_alert=True)

    # ---------- QML Properties ----------

    @Property("QVariantMap", notify=settingsChanged)
    def ui(self) -> dict[str, str]:
        return self.i18n.ui_map()

    @Property(str, notify=settingsChanged)
    def language(self) -> str:
        return self._language

    @Property(str, notify=settingsChanged)
    def languageName(self) -> str:
        return self.i18n.current.name

    @Property(list, notify=settingsChanged)
    def availableLanguages(self) -> list[dict[str, str]]:
        return self.i18n.available_languages()

    @Property(bool, notify=gazeUpdated)
    def faceDetected(self) -> bool:
        return self._snap.face_detected

    @Property(bool, notify=gazeUpdated)
    def faceCentered(self) -> bool:
        return self._snap.face_centered

    @Property(str, notify=gazeUpdated)
    def positionStatus(self) -> str:
        return self._snap.position_status

    @Property(str, notify=gazeUpdated)
    def positionHint(self) -> str:
        key = self._snap.position_hint_key
        if key:
            return self.i18n.t(key)
        return self._snap.position_hint

    @Property(float, notify=gazeUpdated)
    def headYaw(self) -> float:
        return round(self._snap.head_yaw, 1)

    @Property(float, notify=gazeUpdated)
    def normX(self) -> float:
        return self._snap.norm_x

    @Property(float, notify=gazeUpdated)
    def normY(self) -> float:
        return self._snap.norm_y

    @Property(float, notify=gazeUpdated)
    def normBlink(self) -> float:
        return self._snap.norm_blink

    @Property(str, notify=gazeUpdated)
    def activeDirection(self) -> str:
        return self._snap.direction

    @Property(float, notify=gazeUpdated)
    def dwellProgress(self) -> float:
        return self._snap.dwell_progress

    @Property(bool, notify=gazeUpdated)
    def awaitingUnlock(self) -> bool:
        return self._snap.awaiting_unlock

    @Property(int, notify=gazeUpdated)
    def unlockBlinks(self) -> int:
        return self._snap.unlock_blinks

    @Property(bool, notify=gazeUpdated)
    def lowLightBoost(self) -> bool:
        return self._snap.low_light_boost

    @Property(float, notify=gazeUpdated)
    def cameraFps(self) -> float:
        return round(self._snap.fps, 1)

    @Property(str, notify=gazeUpdated)
    def cameraError(self) -> str:
        return self.tracker.camera_error

    @Property(int, notify=previewFrameReady)
    def previewSeq(self) -> int:
        return self._preview_seq

    # Board properties
    @Property(str, notify=boardChanged)
    def currentScreen(self) -> str:
        return self._screen

    @Property(str, notify=boardChanged)
    def screenTitle(self) -> str:
        key_map = {
            "home": "screen_home",
            "yesno": "screen_yesno",
            "urgente": "screen_urgente",
            "dor": "screen_dor",
            "temperatura": "screen_temperatura",
            "conversa": "screen_conversa",
            "keyboard": "screen_keyboard",
        }
        key = key_map.get(self._screen)
        return self.i18n.t(key) if key else "OLHAR"

    @Property(str, notify=boardChanged)
    def upBarLabel(self) -> str:
        if self._control_mode == "navigate":
            return self.i18n.t("up_nav_select")
        if self._screen == "keyboard":
            if self.keyboard.depth > 0:
                return self.i18n.t("up_kb_back")
            if self.keyboard.text.strip():
                return self.i18n.t("up_kb_finish")
            return self.i18n.t("up_go_home")
        if len(self._split_stack) > 1:
            return self.i18n.t("up_see_all")
        if self._screen == "home":
            return self.i18n.t("up_home_hint")
        return self.i18n.t("up_go_home")

    @Property(str, notify=boardChanged)
    def kbPlaceholder(self) -> str:
        al = self.keyboard.alphabet_left
        ar = self.keyboard.alphabet_right
        left_rng = f"{al[0]}–{al[-1]}" if al else "A–L"
        right_rng = f"{ar[0]}–{ar[-1]}" if ar else "M–Z"
        return self.i18n.t("kb_placeholder", left=left_rng, right=right_rng)

    @Property(list, notify=boardChanged)
    def leftHalfItems(self) -> list[dict[str, Any]]:
        left, _ = self._split_pool()
        return left

    @Property(list, notify=boardChanged)
    def rightHalfItems(self) -> list[dict[str, Any]]:
        _, right = self._split_pool()
        return right

    @Property(str, notify=boardChanged)
    def leftHalfTitle(self) -> str:
        if self._screen == "keyboard":
            left, _ = self._split_pool()
            return self.keyboard.half_title(left)
        return ""

    @Property(str, notify=boardChanged)
    def rightHalfTitle(self) -> str:
        if self._screen == "keyboard":
            _, right = self._split_pool()
            return self.keyboard.half_title(right)
        return ""

    @Property(list, notify=boardChanged)
    def flatItems(self) -> list[dict[str, Any]]:
        return list(self._current_pool())

    @Property(int, notify=boardChanged)
    def navIndex(self) -> int:
        return self._nav_index

    @Property(int, notify=boardChanged)
    def scanSlot(self) -> int:
        return self._scan_slot

    @Property(int, notify=boardChanged)
    def splitDepth(self) -> int:
        if self._screen == "keyboard":
            return self.keyboard.depth
        return max(0, len(self._split_stack) - 1)

    @Property(str, notify=boardChanged)
    def typedText(self) -> str:
        return self.keyboard.text

    # Speech & History
    @Property(str, notify=speechChanged)
    def lastSpoken(self) -> str:
        return self._last_spoken

    @Property(bool, notify=speechChanged)
    def hasSpokenPhrase(self) -> bool:
        return bool(self._last_real_spoken)

    @Property(str, notify=speechChanged)
    def lastSpokenAccent(self) -> str:
        return self._last_spoken_accent

    @Property(list, notify=speechChanged)
    def history(self) -> list[dict[str, str]]:
        return self._history

    # Settings & overlays
    @Property(str, notify=settingsChanged)
    def patientName(self) -> str:
        return self._patient_name

    @Property(str, notify=settingsChanged)
    def voiceName(self) -> str:
        return self._voice_name

    @Property(float, notify=settingsChanged)
    def speechSpeed(self) -> float:
        return self._speech_speed

    @Property(list, notify=settingsChanged)
    def availableVoices(self) -> list[dict]:
        return self.tts.available_voices()

    @Property(str, notify=settingsChanged)
    def ttsEngineName(self) -> str:
        return self.tts.engine_name

    @Property(str, notify=settingsChanged)
    def phrasePreset(self) -> str:
        return self._phrase_preset

    @Property(list, notify=settingsChanged)
    def availablePresets(self) -> list[dict]:
        return list(self.i18n.current.presets_meta)

    # Downloads & missing models
    @Property(bool, notify=downloadChanged)
    def missingModels(self) -> bool:
        return not self._model_path.exists()

    @Property(bool, notify=downloadChanged)
    def missingVoiceModel(self) -> bool:
        return not self.tts.has_neural_voice_for_language()

    @Property(bool, notify=downloadChanged)
    def downloadingModels(self) -> bool:
        return self._downloading_models

    @Property(float, notify=downloadChanged)
    def downloadProgress(self) -> float:
        return self._download_progress

    @Property(str, notify=downloadChanged)
    def downloadStatus(self) -> str:
        return self._download_status

    # Phrase Manager
    @Property(str, notify=phrasesChanged)
    def managePhrasesCategory(self) -> str:
        return self._manage_phrases_cat

    @Property(list, notify=phrasesChanged)
    def managedPhrases(self) -> list[dict[str, Any]]:
        return self.phrases.to_dicts(self._manage_phrases_cat)

    @Property(str, notify=settingsChanged)
    def controlMode(self) -> str:
        return self._control_mode

    @Property(str, notify=settingsChanged)
    def scanTrigger(self) -> str:
        return self._scan_trigger

    @Property(int, notify=settingsChanged)
    def dwellMs(self) -> int:
        return self._dwell_ms

    @Property(int, notify=settingsChanged)
    def scanIntervalMs(self) -> int:
        return self._scan_interval_ms

    @Property(str, notify=settingsChanged)
    def sensitivity(self) -> str:
        return self._sensitivity

    @Property(str, notify=settingsChanged)
    def unlockMode(self) -> str:
        return self._unlock_mode

    @Property(int, notify=settingsChanged)
    def doubleBlinkWindowMs(self) -> int:
        return self._double_blink_window_ms

    @Property(bool, notify=settingsChanged)
    def soundCues(self) -> bool:
        return self._sound_cues

    @Property(bool, notify=settingsChanged)
    def paused(self) -> bool:
        return self._paused

    @Property(bool, notify=settingsChanged)
    def caregiverOpen(self) -> bool:
        return self._caregiver_open

    @Property(bool, notify=settingsChanged)
    def onboardingOpen(self) -> bool:
        return self._onboarding_open

    @Property(int, notify=settingsChanged)
    def onboardingStep(self) -> int:
        return self._onboarding_step

    @Property(bool, notify=gazeUpdated)
    def faceLostAlert(self) -> bool:
        return self._face_lost_alert

    @Property(bool, notify=settingsChanged)
    def batteryLow(self) -> bool:
        return self._battery_low

    @Property(int, notify=settingsChanged)
    def batteryPct(self) -> int:
        return self._battery_pct

    @Property(bool, notify=settingsChanged)
    def historyOpen(self) -> bool:
        return self._history_open

    @Property(bool, notify=settingsChanged)
    def positionOpen(self) -> bool:
        return self._position_open

    @Property(bool, notify=settingsChanged)
    def feedbackOpen(self) -> bool:
        return self._feedback_open

    @Property(int, notify=settingsChanged)
    def cameraIndex(self) -> int:
        return self._camera_index

    @Property(list, notify=settingsChanged)
    def availableCameras(self) -> list[dict]:
        return self._cameras

    @Property(bool, notify=settingsChanged)
    def recordWebcam(self) -> bool:
        return self._record_webcam

    # Session recording properties
    @Property(bool, notify=sessionChanged)
    def isRecording(self) -> bool:
        return self.recorder.active

    @Property(int, notify=sessionChanged)
    def recordingSeconds(self) -> int:
        return int(self.recorder.elapsed_seconds)

    @Property(int, notify=sessionChanged)
    def frictionCount(self) -> int:
        return self.recorder.marker_count

    @Property(bool, notify=sessionChanged)
    def voiceRecording(self) -> bool:
        return self._voice_recording

    @Property(bool, notify=sessionChanged)
    def hasVoiceNote(self) -> bool:
        return self._has_voice_note

    @Property(str, notify=sessionChanged)
    def lastSessionName(self) -> str:
        return self._last_session_name

    @Property(bool, notify=sessionChanged)
    def missionActive(self) -> bool:
        return self._mission_active

    @Property(str, notify=sessionChanged)
    def missionTitle(self) -> str:
        missions = self._missions()
        if self._mission_active and 0 <= self._mission_idx < len(missions):
            return missions[self._mission_idx]["title"]
        return ""

    @Property(str, notify=sessionChanged)
    def missionInstruction(self) -> str:
        missions = self._missions()
        if self._mission_active and 0 <= self._mission_idx < len(missions):
            return missions[self._mission_idx]["instruction"]
        return ""

    @Property(list, notify=sessionChanged)
    def missionList(self) -> list[dict[str, str]]:
        return list(self._missions())

    @Property(int, notify=sessionChanged)
    def missionIndex(self) -> int:
        return self._mission_idx

    @Property(int, notify=sessionChanged)
    def missionTotal(self) -> int:
        return len(self._missions())

    @Property(str, notify=sessionChanged)
    def wizardStage(self) -> str:
        return self._wizard_stage

    @Property(list, notify=sessionChanged)
    def missionResults(self) -> list[dict[str, Any]]:
        return self._mission_results

    # Calibration
    @Property(bool, notify=calibrationChanged)
    def isCalibrated(self) -> bool:
        return self.tracker.calibration.calibrated

    @Property(bool, notify=calibrationChanged)
    def calActive(self) -> bool:
        return self._cal_active

    @Property(str, notify=calibrationChanged)
    def calTitle(self) -> str:
        return self._cal_steps[self._cal_step_index][1]

    @Property(str, notify=calibrationChanged)
    def calInstruction(self) -> str:
        return self._cal_steps[self._cal_step_index][2]

    @Property(float, notify=calibrationChanged)
    def calDotX(self) -> float:
        return self._cal_steps[self._cal_step_index][3]

    @Property(float, notify=calibrationChanged)
    def calDotY(self) -> float:
        return self._cal_steps[self._cal_step_index][4]

    @Property(float, notify=calibrationChanged)
    def calProgress(self) -> float:
        total = 3.0 if self._cal_quick_mode else 3.2
        return max(0.0, min(1.0, 1.0 - self._cal_countdown / total))

    @Property(bool, notify=calibrationChanged)
    def calIsOptional(self) -> bool:
        return (not self._cal_quick_mode) and (self._cal_step_index == 4)
