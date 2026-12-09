from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import wave
from pathlib import Path
from typing import Optional

import cv2
import numpy as np


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_windows() -> bool:
    return sys.platform == "win32"


def configure_qt_platform() -> None:
    if sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")


def camera_label(index: int) -> str:
    if sys.platform.startswith("linux"):
        return f"/dev/video{index}"
    return f"Câmera {index + 1}"


def open_camera(index: int) -> Optional[cv2.VideoCapture]:
    backends: list[Optional[int]] = []
    if sys.platform.startswith("linux") and hasattr(cv2, "CAP_V4L2"):
        backends.append(cv2.CAP_V4L2)
    elif sys.platform == "darwin" and hasattr(cv2, "CAP_AVFOUNDATION"):
        backends.append(cv2.CAP_AVFOUNDATION)
    elif sys.platform == "win32" and hasattr(cv2, "CAP_DSHOW"):
        backends.append(cv2.CAP_DSHOW)
    backends.append(None)

    cap: Optional[cv2.VideoCapture] = None
    for backend in backends:
        candidate = cv2.VideoCapture(index) if backend is None else cv2.VideoCapture(index, backend)
        if candidate.isOpened():
            cap = candidate
            break
        candidate.release()

    if cap is None:
        return None

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


def list_cameras(max_probe: int = 5) -> list[dict]:
    """Discover available capture cameras across Linux, macOS, and Windows."""
    cams: list[dict] = []
    if sys.platform.startswith("linux"):
        v4l_dir = Path("/sys/class/video4linux")
        if v4l_dir.exists():
            for entry in sorted(v4l_dir.glob("video*"), key=lambda p: int(p.name[5:]) if p.name[5:].isdigit() else 99):
                if not entry.name[5:].isdigit():
                    continue
                idx = int(entry.name[5:])
                name_file = entry / "name"
                name = name_file.read_text(encoding="utf-8", errors="ignore").strip() if name_file.exists() else f"video{idx}"
                cap = cv2.VideoCapture(idx, cv2.CAP_V4L2) if hasattr(cv2, "CAP_V4L2") else cv2.VideoCapture(idx)
                ok = cap.isOpened()
                if ok:
                    ret, _ = cap.read()
                    ok = bool(ret)
                cap.release()
                if ok:
                    cams.append({"index": idx, "name": f"{name} (/dev/video{idx})"})
            return cams or [{"index": 0, "name": "Câmera padrão (/dev/video0)"}]

    for idx in range(max_probe):
        cap = open_camera(idx)
        if cap is None:
            continue
        ok, _ = cap.read()
        cap.release()
        if ok:
            cams.append({"index": idx, "name": f"Câmera {idx + 1}"})
    return cams or [{"index": 0, "name": "Câmera padrão"}]


def _linux_wav_player_cmd(wav_path: Path) -> Optional[list[str]]:
    for binary in ("pw-play", "paplay", "aplay"):
        found = shutil.which(binary)
        if found:
            return [found, str(wav_path)]
    return None


class AudioPlayer:
    """Cross-platform interruptible WAV playback for Linux, macOS, and Windows."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._sd_stop_event = threading.Event()
        self._using_sd = False

    def play_wav_sync(self, wav_path: Path) -> None:
        if not wav_path.exists():
            return

        cmd: Optional[list[str]] = None
        if sys.platform == "darwin" and shutil.which("afplay"):
            cmd = ["afplay", str(wav_path)]
        elif sys.platform.startswith("linux"):
            cmd = _linux_wav_player_cmd(wav_path)

        if cmd is not None:
            self._play_subprocess(cmd)
            return

        if self._play_sounddevice(wav_path):
            return

        if sys.platform == "win32":
            self._play_winsound(wav_path)

    def _play_subprocess(self, cmd: list[str], env: Optional[dict[str, str]] = None) -> None:
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
            with self._lock:
                self._proc = proc
            proc.wait(timeout=20)
        except Exception:
            pass
        finally:
            with self._lock:
                self._proc = None

    def speak_os_tts_sync(self, text: str, espeak_voice: str = "en-us", speed: float = 1.0) -> bool:
        """Interruptible OS-native TTS fallback when no offline neural voice is installed."""
        clean = text.strip()
        if not clean:
            return False
        clamped_speed = max(0.7, min(1.4, float(speed)))
        if sys.platform == "darwin" and shutil.which("say"):
            wpm = int(round(175 * clamped_speed))
            self._play_subprocess(["say", "-r", str(wpm), "--", clean])
            return True
        if sys.platform == "win32" and shutil.which("powershell"):
            rate = max(-6, min(6, int(round((clamped_speed - 1.0) * 10))))
            env = dict(os.environ)
            env["OLHAR_TTS_TEXT"] = clean
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.Rate = {rate}; "
                "$s.Speak($env:OLHAR_TTS_TEXT)"
            )
            self._play_subprocess(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                env=env,
            )
            return True
        if sys.platform.startswith("linux"):
            wpm = int(round(160 * clamped_speed))
            for binary in ("espeak-ng", "espeak"):
                found = shutil.which(binary)
                if found:
                    self._play_subprocess([found, "-v", espeak_voice, "-s", str(wpm), "--", clean])
                    return True
            if shutil.which("spd-say"):
                self._play_subprocess(["spd-say", "-w", "--", clean])
                return True
        return False

    def _play_sounddevice(self, wav_path: Path) -> bool:
        try:
            import sounddevice as sd
        except Exception:
            return False

        try:
            with wave.open(str(wav_path), "rb") as wf:
                sr = wf.getframerate()
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                frames = wf.readframes(wf.getnframes())
            if sampwidth != 2 or not frames:
                return False
            pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
            if channels > 1:
                pcm = pcm.reshape(-1, channels)

            self._sd_stop_event.clear()
            with self._lock:
                self._using_sd = True
            sd.play(pcm, samplerate=sr, blocking=False)
            duration = len(pcm) / max(sr, 1)
            self._sd_stop_event.wait(timeout=min(duration + 0.35, 20.0))
            if self._sd_stop_event.is_set():
                sd.stop()
            else:
                sd.wait()
            return True
        except Exception:
            return False
        finally:
            with self._lock:
                self._using_sd = False

    def _play_winsound(self, wav_path: Path) -> None:
        try:
            import winsound

            winsound.PlaySound(str(wav_path), winsound.SND_FILENAME)
        except Exception:
            pass

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            using_sd = self._using_sd
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        if using_sd:
            self._sd_stop_event.set()
            try:
                import sounddevice as sd

                sd.stop()
            except Exception:
                pass
        if sys.platform == "win32":
            try:
                import winsound

                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass


def _windows_ensure_alert_volume(level: float) -> None:
    """Best-effort unmute & volume boost on Windows (winmm + optional pycaw/CoreAudio)."""
    scalar = max(0.0, min(1.0, float(level)))
    try:
        import ctypes

        chan = int(round(scalar * 0xFFFF)) & 0xFFFF
        dword = chan | (chan << 16)
        ctypes.windll.winmm.waveOutSetVolume(0, dword)
    except Exception:
        pass

    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL  # type: ignore[import-not-found]
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore[import-not-found]

        devices = AudioUtilities.GetSpeakers()
        iface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = cast(iface, POINTER(IAudioEndpointVolume))
        vol.SetMute(0, None)
        vol.SetMasterVolumeLevelScalar(scalar, None)
        return
    except Exception:
        pass

    if shutil.which("powershell"):
        ps = (
            "$code = @'\n"
            "using System; using System.Runtime.InteropServices;\n"
            "[Guid(\"5CDF2C82-841E-4546-9722-0CF74078229A\"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]\n"
            "interface IAudioEndpointVolume { int _0(); int _1(); int _2(); int _3(); int _4(); int _5(); "
            "int SetMasterVolumeLevelScalar(float fLevel, Guid pguidEventContext); int _7(); int _8(); int _9(); int _10(); "
            "int SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, Guid pguidEventContext); }\n"
            "[Guid(\"D666063F-1587-4E43-81F1-B948E807363F\"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]\n"
            "interface IMMDevice { int Activate(ref Guid id, int clsCtx, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o); }\n"
            "[Guid(\"A95664D2-9614-4F35-A746-DE8DB63617E6\"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]\n"
            "interface IMMDeviceEnumerator { int _0(); int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice dev); }\n"
            "[ComImport, Guid(\"BCDE0395-E52F-467C-8E3D-C4579291692E\")] class MMDeviceEnumerator {}\n"
            "public static class Vol { public static void Set(float lvl) { "
            "var e = (IMMDeviceEnumerator)new MMDeviceEnumerator(); IMMDevice d; e.GetDefaultAudioEndpoint(0, 1, out d); "
            "object o; var iid = typeof(IAudioEndpointVolume).GUID; d.Activate(ref iid, 23, IntPtr.Zero, out o); "
            "var v = (IAudioEndpointVolume)o; v.SetMute(false, Guid.Empty); v.SetMasterVolumeLevelScalar(lvl, Guid.Empty); } }\n"
            "'@; Add-Type -TypeDefinition $code; [Vol]::Set(" + f"{scalar:.2f}" + ")"
        )
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
        except Exception:
            pass


def ensure_alert_volume(level: float = 0.92) -> None:
    """Best-effort unmute & volume boost so emergency alerts stay audible across OSes."""
    pct = max(0, min(100, int(round(level * 100))))
    try:
        if sys.platform.startswith("linux"):
            if shutil.which("wpctl"):
                subprocess.run(
                    ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                )
                subprocess.run(
                    ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{level:.2f}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                )
            elif shutil.which("pactl"):
                subprocess.run(
                    ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                )
                subprocess.run(
                    ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                )
        elif sys.platform == "darwin" and shutil.which("osascript"):
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    "set volume output muted false",
                    "-e",
                    f"set volume output volume {pct}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        elif sys.platform == "win32":
            _windows_ensure_alert_volume(level)
    except Exception:
        pass


class VoiceRecorder:
    """Cross-platform 16 kHz mono WAV recorder for optional caregiver voice notes."""

    SAMPLE_RATE = 16000

    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        self._stream = None
        self._chunks: list[np.ndarray] = []
        self._path: Optional[Path] = None
        self._lock = threading.Lock()

    def start(self, out_path: Path) -> bool:
        self.stop()
        self._path = out_path

        if sys.platform.startswith("linux") and shutil.which("pw-record"):
            try:
                self._proc = subprocess.Popen(
                    ["pw-record", "--format", "s16", "--rate", str(self.SAMPLE_RATE), "--channels", "1", str(out_path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True
            except Exception:
                self._proc = None

        try:
            import sounddevice as sd

            self._chunks = []

            def _callback(indata, _frames, _time_info, _status):
                with self._lock:
                    self._chunks.append(indata.copy())

            stream = sd.InputStream(
                samplerate=self.SAMPLE_RATE,
                channels=1,
                dtype="int16",
                callback=_callback,
            )
            stream.start()
            self._stream = stream
            return True
        except Exception:
            self._stream = None
            return False

    def stop(self) -> bool:
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                pass
        self._proc = None

        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

            with self._lock:
                chunks = list(self._chunks)
                self._chunks = []
            if chunks and self._path is not None:
                try:
                    pcm = np.concatenate(chunks, axis=0).astype(np.int16)
                    self._path.parent.mkdir(parents=True, exist_ok=True)
                    with wave.open(str(self._path), "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(self.SAMPLE_RATE)
                        wf.writeframes(pcm.tobytes())
                except Exception:
                    pass

        return bool(self._path and self._path.exists() and self._path.stat().st_size > 1000)


def read_battery_status() -> Optional[tuple[int, bool]]:
    """Return (percent, is_discharging) across Linux, macOS, and Windows, or None if unavailable."""
    try:
        if sys.platform.startswith("linux"):
            ps_dir = Path("/sys/class/power_supply")
            if ps_dir.exists():
                for bat in sorted(ps_dir.glob("BAT*")):
                    cap_file = bat / "capacity"
                    status_file = bat / "status"
                    if cap_file.exists() and status_file.exists():
                        pct = int(cap_file.read_text(encoding="utf-8").strip())
                        status = status_file.read_text(encoding="utf-8").strip().lower()
                        return pct, status == "discharging"
        elif sys.platform == "darwin" and shutil.which("pmset"):
            out = subprocess.check_output(["pmset", "-g", "batt"], text=True, timeout=2)
            match = re.search(r"(\d+)%;\s*([^;]+);", out)
            if match:
                pct = int(match.group(1))
                state = match.group(2).strip().lower()
                return pct, state == "discharging"
        elif sys.platform == "win32":
            import ctypes

            class _SystemPowerStatus(ctypes.Structure):
                _fields_ = [
                    ("ACLineStatus", ctypes.c_byte),
                    ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte),
                    ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong),
                    ("BatteryFullLifeTime", ctypes.c_ulong),
                ]

            status = _SystemPowerStatus()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
                pct = int(status.BatteryLifePercent)
                if 0 <= pct <= 100:
                    return pct, status.ACLineStatus == 0
    except Exception:
        pass
    return None


class SleepInhibitor:
    """Keep screen and system awake while Olhar is running on macOS and Windows."""

    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ES_DISPLAY_REQUIRED = 0x00000002

    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        self._active = False

    def acquire(self) -> None:
        if self._active:
            return
        try:
            if sys.platform == "darwin" and shutil.which("caffeinate"):
                self._proc = subprocess.Popen(
                    ["caffeinate", "-diu", "-w", str(os.getpid())],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self._active = True
            elif sys.platform == "win32":
                import ctypes

                flags = self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED | self.ES_DISPLAY_REQUIRED
                ctypes.windll.kernel32.SetThreadExecutionState(flags)
                self._active = True
        except Exception:
            pass

    def release(self) -> None:
        if not self._active:
            return
        try:
            if self._proc and self._proc.poll() is None:
                self._proc.terminate()
            self._proc = None
            if sys.platform == "win32":
                import ctypes

                ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
        except Exception:
            pass
        finally:
            self._active = False
