from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import math
import queue
import re
import sys
import threading
import wave
from pathlib import Path
from typing import Any, Optional

import numpy as np
import onnxruntime as ort

from .download_models import (
    CANORA_G2P_SHA256,
    CANORA_VOICE_ASSETS,
    PIPER_VOICE_CATALOG,
    is_voice_installed,
    sha256_file,
)
from .platform_utils import AudioPlayer, ensure_alert_volume


def _import_piper(submodule: str = "") -> Any:
    """Import piper_tts (newer releases) with fallback to legacy piper package name."""
    suffix = f".{submodule}" if submodule else ""
    last_exc: Optional[Exception] = None
    for pkg in ("piper_tts", "piper"):
        try:
            return importlib.import_module(f"{pkg}{suffix}")
        except ModuleNotFoundError as exc:
            last_exc = exc
    raise last_exc or ModuleNotFoundError("No module named 'piper_tts'")


def _write_wav_int16(path: Path, audio_f32: np.ndarray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = float(np.max(np.abs(audio_f32))) if audio_f32.size else 0.0
    if peak > 0.98:
        audio_f32 = audio_f32 * (0.95 / peak)
    pcm = (np.clip(audio_f32, -1.0, 1.0) * 32767.0).astype(np.int16)
    tmp = path.with_suffix(".tmp.wav")
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    tmp.replace(path)


class _InProcessEspeak:
    """Drop-in replacement for g2p_pt._TiedEspeak using piper_tts's bundled C espeakbridge."""

    _AFFRICATE_MAP = (
        ("tʃ", "ʧ"),
        ("dʒ", "ʤ"),
        ("ts", "ʦ"),
        ("dz", "ʣ"),
        ("tɕ", "ʨ"),
        ("dʑ", "ʥ"),
    )

    def __init__(self, voice: str = "pt-br"):
        espeakbridge = _import_piper("espeakbridge")
        phonemize_espeak = _import_piper("phonemize_espeak")

        self._bridge = espeakbridge
        self._lock = phonemize_espeak.ESPEAK_LOCK
        self.voice = voice
        with self._lock:
            self._bridge.initialize(str(phonemize_espeak.ESPEAK_DATA_DIR))

    def __call__(self, lines: list[str]) -> list[str]:
        out: list[str] = []
        with self._lock:
            self._bridge.set_voice(self.voice)
            for line in lines:
                clauses = self._bridge.get_phonemes(line)
                ph = " ".join(p.strip() for p, _, _ in clauses if p.strip())
                ph = re.sub(r"\([^)]+\)", "", ph)
                for src, dst in self._AFFRICATE_MAP:
                    ph = ph.replace(src, dst)
                out.append(ph.strip())
        return out


class TTSEngine:
    """Multi-language offline neural TTS (Canora pt-BR + Piper universal + OS fallback) with disk WAV cache."""

    SAMPLE_RATE = 24000
    CANORA_VOICES = (
        {"id": "beatriz", "label": "Beatriz (Feminina)", "engine": "canora"},
        {"id": "rafael", "label": "Rafael (Masculina)", "engine": "canora"},
    )

    def __init__(
        self,
        models_dir: Path,
        cache_dir: Path,
        voice_name: str = "en_US-lessac-medium",
        language: str = "en_US",
        espeak_voice: str = "en-us",
        speech_speed: float = 1.0,
    ):
        self.models_dir = models_dir
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._canora_dir = models_dir / "canora"
        self._language = language
        self._espeak_voice = espeak_voice
        self._voice_name = voice_name or ("beatriz" if language == "pt_BR" else "en_US-lessac-medium")
        self._speed: float = max(0.70, min(1.40, float(speech_speed)))
        self._locale_voices: list[dict[str, str]] = []

        # Canora state
        self._session: Optional[ort.InferenceSession] = None
        self._vocab: dict[str, int] = {}
        self._voice_table: Optional[np.ndarray] = None
        self._g2p = None

        # Piper state (supports hot-swapping any language/voice ONNX)
        self._piper_voice = None
        self._piper_loaded_id: str = ""

        self._engine_name = "System TTS"
        self._init_lock = threading.Lock()
        self._synth_lock = threading.Lock()

        self._play_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self._stop_event = threading.Event()
        self._live_busy = threading.Event()
        self._player = AudioPlayer()
        self._muted = False

        self._tone_select = self.cache_dir / "_tone_select.wav"
        self._tone_tick = self.cache_dir / "_tone_tick.wav"
        self._tone_unlock = self.cache_dir / "_tone_unlock.wav"
        self._tone_alert = self.cache_dir / "_tone_alert.wav"
        self._ensure_tones()

        self._worker = threading.Thread(target=self._playback_loop, name="TTSWorker", daemon=True)
        self._worker.start()

    @property
    def engine_name(self) -> str:
        return self._engine_name

    @property
    def voice_name(self) -> str:
        return self._voice_name

    @property
    def speech_speed(self) -> float:
        return self._speed

    def _find_piper_model(self, voice_id: str) -> Optional[Path]:
        for base in (self.models_dir, self.models_dir / "piper"):
            cand = base / f"{voice_id}.onnx"
            cfg = base / f"{voice_id}.onnx.json"
            if cand.exists() and cand.stat().st_size > 0 and cfg.exists():
                return cand
        return None

    def _discover_local_piper_voices(self, lang_prefix: str) -> list[dict[str, object]]:
        found: list[dict[str, object]] = []
        seen: set[str] = set()
        prefix_lo = lang_prefix.lower()
        short_prefix = prefix_lo.split("_")[0] + "_"
        for base in (self.models_dir, self.models_dir / "piper"):
            if not base.exists():
                continue
            for onnx in sorted(base.glob("*.onnx")):
                vid = onnx.stem
                if vid in seen or not (base / f"{vid}.onnx.json").exists():
                    continue
                vid_lo = vid.lower()
                if vid_lo.startswith(prefix_lo) or vid_lo.startswith(short_prefix):
                    seen.add(vid)
                    pretty = vid.replace("_", " ").replace("-", " · ")
                    found.append(
                        {
                            "id": vid,
                            "label": f"{pretty} (Piper)",
                            "engine": "piper",
                            "installed": True,
                            "downloadable": vid in PIPER_VOICE_CATALOG,
                        }
                    )
        return found

    def available_voices(
        self,
        language: Optional[str] = None,
        locale_voices: Optional[list[dict[str, str]]] = None,
    ) -> list[dict[str, object]]:
        lang = language or self._language
        declared = locale_voices if locale_voices is not None else self._locale_voices
        voices: list[dict[str, object]] = []
        seen: set[str] = set()

        if declared:
            for item in declared:
                vid = str(item.get("id", "")).strip()
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                installed = is_voice_installed(vid, self.models_dir)
                downloadable = (vid in CANORA_VOICE_ASSETS) or (vid in PIPER_VOICE_CATALOG)
                voices.append(
                    {
                        "id": vid,
                        "label": str(item.get("label", vid)),
                        "engine": str(item.get("engine", "piper")),
                        "installed": installed,
                        "downloadable": downloadable,
                    }
                )
        elif lang == "pt_BR":
            for v in self.CANORA_VOICES:
                vid = v["id"]
                seen.add(vid)
                voices.append(
                    {
                        "id": vid,
                        "label": v["label"],
                        "engine": "canora",
                        "installed": is_voice_installed(vid, self.models_dir),
                        "downloadable": True,
                    }
                )

        # Also include any community-dropped Piper ONNX models matching this language!
        for extra in self._discover_local_piper_voices(lang):
            if str(extra["id"]) not in seen:
                seen.add(str(extra["id"]))
                voices.append(extra)

        if not voices:
            voices.append(
                {
                    "id": "system",
                    "label": "System TTS",
                    "engine": "system",
                    "installed": True,
                    "downloadable": False,
                }
            )
        return voices

    def has_neural_voice_for_language(self) -> bool:
        return any(bool(v.get("installed")) and v.get("engine") != "system" for v in self.available_voices())

    def set_language(
        self,
        language: str,
        espeak_voice: str,
        preferred_voice: Optional[str] = None,
        locale_voices: Optional[list[dict[str, str]]] = None,
    ) -> str:
        with self._synth_lock:
            self._language = language
            self._espeak_voice = espeak_voice
            if locale_voices is not None:
                self._locale_voices = list(locale_voices)

            voices = self.available_voices(language, self._locale_voices)
            valid_ids = [str(v["id"]) for v in voices]
            installed_ids = [str(v["id"]) for v in voices if v.get("installed")]

            chosen = preferred_voice if preferred_voice in valid_ids else ""
            if not chosen or (chosen not in installed_ids and installed_ids):
                chosen = installed_ids[0] if installed_ids else (valid_ids[0] if valid_ids else "system")

            self._voice_name = chosen
            self._piper_voice = None
            self._piper_loaded_id = ""
            if chosen in CANORA_VOICE_ASSETS and self._session is not None:
                vpath = self._canora_dir / f"{chosen}.bin"
                if vpath.exists():
                    self._voice_table = np.fromfile(vpath, dtype=np.float32).reshape(-1, 256)
                    self._engine_name = f"Canora {chosen.title()} (pt-BR)"
            else:
                self._engine_name = "System TTS"
            return self._voice_name

    def set_voice(self, voice_name: str) -> None:
        clean = (voice_name or "").strip()
        if not clean:
            return
        with self._synth_lock:
            self._voice_name = clean
            if clean in CANORA_VOICE_ASSETS:
                voice_path = self._canora_dir / f"{clean}.bin"
                if self._session is not None and voice_path.exists():
                    self._voice_table = np.fromfile(voice_path, dtype=np.float32).reshape(-1, 256)
                    self._engine_name = f"Canora {clean.title()} (pt-BR)"
            else:
                if self._piper_loaded_id != clean:
                    self._piper_voice = None
                    self._piper_loaded_id = ""

    def set_speed(self, speed: float) -> None:
        with self._synth_lock:
            self._speed = round(max(0.70, min(1.40, float(speed))), 2)

    def reload_models(self) -> None:
        with self._synth_lock:
            self._piper_voice = None
            self._piper_loaded_id = ""
            if self._voice_name in CANORA_VOICE_ASSETS:
                vpath = self._canora_dir / f"{self._voice_name}.bin"
                if self._session is not None and vpath.exists():
                    self._voice_table = np.fromfile(vpath, dtype=np.float32).reshape(-1, 256)
                    self._engine_name = f"Canora {self._voice_name.title()} (pt-BR)"

    def _ensure_tones(self) -> None:
        sr = 24000
        if not self._tone_tick.exists():
            t = np.linspace(0, 0.055, int(sr * 0.055), endpoint=False)
            env = np.sin(np.pi * t / 0.055)
            sig = 0.18 * env * np.sin(2 * math.pi * 660 * t)
            _write_wav_int16(self._tone_tick, sig.astype(np.float32), sr)

        if not self._tone_select.exists():
            t1 = np.linspace(0, 0.07, int(sr * 0.07), endpoint=False)
            t2 = np.linspace(0, 0.10, int(sr * 0.10), endpoint=False)
            s1 = 0.28 * np.sin(np.pi * t1 / 0.07) * np.sin(2 * math.pi * 587.33 * t1)
            s2 = 0.30 * np.sin(np.pi * t2 / 0.10) * np.sin(2 * math.pi * 880.0 * t2)
            sig = np.concatenate([s1, s2]).astype(np.float32)
            _write_wav_int16(self._tone_select, sig, sr)

        if not self._tone_unlock.exists():
            t1 = np.linspace(0, 0.06, int(sr * 0.06), endpoint=False)
            t2 = np.linspace(0, 0.09, int(sr * 0.09), endpoint=False)
            s1 = 0.22 * np.sin(np.pi * t1 / 0.06) * np.sin(2 * math.pi * 523.25 * t1)
            s2 = 0.25 * np.sin(np.pi * t2 / 0.09) * np.sin(2 * math.pi * 783.99 * t2)
            sig = np.concatenate([s1, s2]).astype(np.float32)
            _write_wav_int16(self._tone_unlock, sig, sr)

        if not self._tone_alert.exists():
            # Clear, attention-getting 3-note rising chime repeated twice (loud enough for hospital hallway)
            parts = []
            notes = [880.0, 1108.73, 1318.51]  # A5, C#6, E6
            for rep in range(2):
                for freq in notes:
                    dur = 0.18
                    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
                    env = np.minimum(1.0, t / 0.012) * np.exp(-4.5 * t)
                    tone = 0.72 * env * (
                        0.75 * np.sin(2 * math.pi * freq * t)
                        + 0.25 * np.sin(2 * math.pi * freq * 2.0 * t)
                    )
                    parts.append(tone)
                    parts.append(np.zeros(int(sr * 0.04)))
                if rep == 0:
                    parts.append(np.zeros(int(sr * 0.18)))
            sig = np.concatenate(parts).astype(np.float32)
            _write_wav_int16(self._tone_alert, sig, sr)

    def _ensure_canora_loaded(self, voice_id: str) -> bool:
        onnx_path = self._canora_dir / "model_quantized.onnx"
        voice_path = self._canora_dir / f"{voice_id}.bin"
        cfg_path = self._canora_dir / "config.json"
        g2p_path = self._canora_dir / "g2p_pt.py"
        if not (onnx_path.exists() and voice_path.exists() and cfg_path.exists() and g2p_path.exists()):
            return False

        if self._session is not None and self._g2p is not None:
            self._voice_table = np.fromfile(voice_path, dtype=np.float32).reshape(-1, 256)
            self._engine_name = f"Canora {voice_id.title()} (pt-BR)"
            return True

        try:
            actual_sha = sha256_file(g2p_path)
            if actual_sha != CANORA_G2P_SHA256:
                raise ValueError(
                    f"Checksum mismatch for {g2p_path.name}: expected {CANORA_G2P_SHA256}, got {actual_sha}"
                )

            spec = importlib.util.spec_from_file_location("canora_g2p_pt", str(g2p_path))
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            sys.modules["canora_g2p_pt"] = mod
            spec.loader.exec_module(mod)

            try:
                g2p = object.__new__(mod.PortugueseG2P)
                g2p.espeak = _InProcessEspeak("pt-br")
            except Exception:
                g2p = mod.PortugueseG2P()

            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            vocab = cfg["vocab"]
            voice_arr = np.fromfile(voice_path, dtype=np.float32).reshape(-1, 256)

            so = ort.SessionOptions()
            so.intra_op_num_threads = 2
            so.inter_op_num_threads = 1
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            session = ort.InferenceSession(
                str(onnx_path),
                sess_options=so,
                providers=["CPUExecutionProvider"],
            )

            self._g2p = g2p
            self._vocab = vocab
            self._voice_table = voice_arr
            self._session = session
            self._engine_name = f"Canora {voice_id.title()} (pt-BR)"
            return True
        except Exception as exc:
            print(f"[TTS] Canora load failed: {exc}", file=sys.stderr)
            return False

    def _ensure_piper_loaded(self, voice_id: str) -> bool:
        if self._piper_voice is not None and self._piper_loaded_id == voice_id:
            return True
        model_path = self._find_piper_model(voice_id)
        if model_path is None:
            return False
        try:
            piper_mod = _import_piper()
            self._piper_voice = piper_mod.PiperVoice.load(str(model_path))
            self._piper_loaded_id = voice_id
            self._engine_name = f"Piper {voice_id}"
            return True
        except Exception as exc:
            print(f"[TTS] Piper load failed for {voice_id}: {exc}", file=sys.stderr)
            return False

    def _resolve_active_backend(self) -> tuple[str, str]:
        """Returns ('canora' | 'piper' | 'system', voice_id)."""
        vid = self._voice_name
        if vid in CANORA_VOICE_ASSETS and self._language == "pt_BR":
            if is_voice_installed(vid, self.models_dir):
                return "canora", vid
            # Try another installed voice for pt_BR
            for cand in self.available_voices():
                if cand.get("installed") and cand.get("engine") == "canora":
                    return "canora", str(cand["id"])
                if cand.get("installed") and cand.get("engine") == "piper":
                    return "piper", str(cand["id"])
            return "system", "system"

        if self._find_piper_model(vid) is not None:
            return "piper", vid

        # Try any installed neural voice matching the active language
        for cand in self.available_voices():
            if not cand.get("installed"):
                continue
            cid = str(cand["id"])
            if cand.get("engine") == "canora" and self._language == "pt_BR":
                return "canora", cid
            if cand.get("engine") == "piper" and self._find_piper_model(cid) is not None:
                return "piper", cid

        return "system", "system"

    def _cache_path(self, text: str) -> Path:
        key = hashlib.sha256(
            f"{self._language}:{self._voice_name}:s{self._speed:.2f}_v2:{text.strip()}".encode("utf-8")
        ).hexdigest()[:20]
        return self.cache_dir / f"{key}.wav"

    def synthesize_to_file(self, text: str) -> Optional[Path]:
        clean = text.strip()
        if not clean:
            return None
        # Convert ALL-CAPS typed sentences to normal case so short words like "AR" aren't spelled as acronyms
        if clean.isupper():
            clean = clean[0].upper() + clean[1:].lower()
        out_path = self._cache_path(clean)
        if out_path.exists() and out_path.stat().st_size > 100:
            return out_path

        with self._synth_lock:
            if out_path.exists() and out_path.stat().st_size > 100:
                return out_path

            backend, vid = self._resolve_active_backend()
            if backend == "canora" and self._ensure_canora_loaded(vid):
                try:
                    assert self._g2p is not None and self._voice_table is not None and self._session is not None
                    phonemes, _ = self._g2p(clean)
                    ids = [self._vocab[c] for c in phonemes if c in self._vocab][:508]
                    if not ids:
                        return None
                    style_idx = min(max(len(ids) - 1, 0), self._voice_table.shape[0] - 1)
                    style = self._voice_table[style_idx : style_idx + 1].astype(np.float32)
                    tokens = np.array([[0] + ids + [0]], dtype=np.int64)
                    speed = np.array([self._speed], dtype=np.float32)
                    audio = self._session.run(
                        None,
                        {"input_ids": tokens, "style": style, "speed": speed},
                    )[0].reshape(-1)
                    _write_wav_int16(out_path, audio.astype(np.float32), self.SAMPLE_RATE)
                    return out_path
                except Exception as exc:
                    print(f"[TTS] Canora synthesis error for {clean!r}: {exc}", file=sys.stderr)

            if backend == "piper" and self._ensure_piper_loaded(vid):
                try:
                    piper_mod = _import_piper()
                    syn_cfg = piper_mod.SynthesisConfig(length_scale=round(1.0 / max(self._speed, 0.5), 3))
                    tmp = out_path.with_suffix(".tmp.wav")
                    with wave.open(str(tmp), "wb") as wf:
                        self._piper_voice.synthesize_wav(clean, wf, syn_config=syn_cfg)
                    tmp.replace(out_path)
                    return out_path
                except Exception as exc:
                    print(f"[TTS] Piper synthesis error for {clean!r}: {exc}", file=sys.stderr)

            self._engine_name = "System TTS"
        return None

    def _play_wav_sync(self, wav_path: Path) -> None:
        if self._muted or not wav_path.exists():
            return
        self._player.play_wav_sync(wav_path)

    def _speak_text_sync(self, text: str) -> None:
        if self._muted:
            return
        wav = self.synthesize_to_file(text)
        if wav:
            self._play_wav_sync(wav)
        else:
            # Fallback to OS-native TTS so speech works immediately in any language
            self._player.speak_os_tts_sync(text, espeak_voice=self._espeak_voice, speed=self._speed)

    def _playback_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                kind, payload = self._play_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if kind == "alert":
                self._live_busy.set()
                try:
                    # Ensure emergency alert is always audible over hospital monitors/hallway noise
                    ensure_alert_volume(0.92)
                    self._play_wav_sync(self._tone_alert)
                    self._speak_text_sync(payload)
                finally:
                    self._live_busy.clear()
            elif kind == "speak":
                self._live_busy.set()
                try:
                    self._speak_text_sync(payload)
                finally:
                    self._live_busy.clear()
            elif kind == "select":
                self._play_wav_sync(self._tone_select)
            elif kind == "tick":
                self._play_wav_sync(self._tone_tick)
            elif kind == "unlock":
                self._play_wav_sync(self._tone_unlock)

    def _drain_queue(self) -> None:
        while not self._play_queue.empty():
            try:
                self._play_queue.get_nowait()
            except queue.Empty:
                break

    def speak(self, text: str, interrupt: bool = True) -> None:
        if interrupt:
            self._drain_queue()
            self._player.stop()
        self._play_queue.put(("speak", text))

    def play_alert(self, message: str = "Por favor, preciso de ajuda!") -> None:
        self._drain_queue()
        self._player.stop()
        self._play_queue.put(("alert", message))

    def play_select_cue(self) -> None:
        if self._play_queue.empty():
            self._play_queue.put(("select", ""))

    def play_tick_cue(self) -> None:
        if self._play_queue.empty():
            self._play_queue.put(("tick", ""))

    def play_unlock_cue(self) -> None:
        if self._play_queue.empty():
            self._play_queue.put(("unlock", ""))

    def _preload_active_backend(self) -> None:
        with self._synth_lock:
            backend, vid = self._resolve_active_backend()
            if backend == "canora":
                self._ensure_canora_loaded(vid)
            elif backend == "piper":
                self._ensure_piper_loaded(vid)

    def prewarm_phrase_async(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean or not self.has_neural_voice_for_language():
            return
        if clean.isupper():
            clean = clean[0].upper() + clean[1:].lower()
        out_path = self._cache_path(clean)
        if out_path.exists() and out_path.stat().st_size > 100:
            return

        def _worker():
            if not self._stop_event.is_set():
                self.synthesize_to_file(clean)

        threading.Thread(target=_worker, name="TTSPrewarmPhrase", daemon=True).start()

    def prewarm_background(self, phrases: list[str]) -> None:
        if not self.has_neural_voice_for_language():
            return

        def _worker():
            import time

            if not self._stop_event.is_set():
                self._preload_active_backend()
            for p in phrases:
                if self._stop_event.is_set():
                    return
                while self._live_busy.is_set() and not self._stop_event.is_set():
                    time.sleep(0.15)
                if not self._stop_event.is_set():
                    self.synthesize_to_file(p)

        threading.Thread(target=_worker, name="TTSPrewarm", daemon=True).start()

    def stop(self) -> None:
        self._stop_event.set()
        self._player.stop()
