from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
import signal
import sys
from pathlib import Path
from typing import Any, Optional


def run_diagnostics(base_dir: Path, as_json: bool = False) -> int:
    """Fast non-GUI health check for humans, caregivers, CI, and AI agents."""
    report: dict[str, Any] = {
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "python_ok": (3, 10) <= sys.version_info[:2] <= (3, 12),
        "dependencies": {},
        "locales": [],
        "models": {},
        "audio_tools": [],
        "qml_ok": False,
    }

    for mod in ("cv2", "mediapipe", "numpy", "onnxruntime", "piper_tts", "PySide6", "sounddevice"):
        candidates = ("piper_tts", "piper") if mod == "piper_tts" else (mod,)
        last_exc: Optional[Exception] = None
        for cand in candidates:
            try:
                importlib.import_module(cand)
                report["dependencies"][mod] = True
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
        if last_exc is not None:
            report["dependencies"][mod] = f"missing ({last_exc})"

    from .download_models import CANORA_VOICE_ASSETS, PIPER_VOICE_CATALOG, TRACKER_ASSET, is_voice_installed
    from .i18n import LocaleManager

    mgr = LocaleManager(extra_dirs=[base_dir / "locales"])
    report["locales"] = mgr.available_languages()

    models_dir = base_dir / "models"
    report["models"]["tracker"] = (models_dir / TRACKER_ASSET.rel_path).exists()
    voices_status: dict[str, bool] = {}
    for vid in list(CANORA_VOICE_ASSETS) + list(PIPER_VOICE_CATALOG):
        voices_status[vid] = is_voice_installed(vid, models_dir)
    report["models"]["voices"] = voices_status

    for tool in ("pw-play", "paplay", "aplay", "afplay", "espeak-ng", "say", "powershell"):
        if shutil.which(tool):
            report["audio_tools"].append(tool)

    # Headless QML syntax check
    if report["dependencies"].get("PySide6") is True:
        prev_qpa = os.environ.get("QT_QPA_PLATFORM")
        try:
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtQml import QQmlComponent, QQmlEngine

            qt_app = QGuiApplication.instance() or QGuiApplication([])
            eng = QQmlEngine()
            comp = QQmlComponent(eng, str(Path(__file__).resolve().parent / "qml" / "Main.qml"))
            report["qml_ok"] = comp.status() == QQmlComponent.Status.Ready
            if not report["qml_ok"]:
                report["qml_error"] = comp.errorString()
            del comp
            del eng
            _ = qt_app
        except Exception as exc:
            report["qml_error"] = str(exc)
        finally:
            if prev_qpa is None:
                os.environ.pop("QT_QPA_PLATFORM", None)
            else:
                os.environ["QT_QPA_PLATFORM"] = prev_qpa

    all_deps_ok = all(v is True for v in report["dependencies"].values())
    exit_code = 0 if (all_deps_ok and report["qml_ok"]) else 1

    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return exit_code

    print(f"Olhar AAC Diagnostics ({report['platform']}, Python {report['python']})")
    print(f"  Dependencies : {'OK' if all_deps_ok else 'MISSING'}")
    for mod, val in report["dependencies"].items():
        if val is not True:
            print(f"    - {mod}: {val}")
    print(f"  Locales      : {', '.join(x['code'] for x in report['locales'])}")
    print(f"  Face Tracker : {'installed' if report['models']['tracker'] else 'NOT downloaded (use UI or python -m app.download_models)'}")
    installed_voices = [k for k, v in voices_status.items() if v]
    print(f"  Voices       : {', '.join(installed_voices) if installed_voices else 'none (OS TTS fallback active)'}")
    print(f"  Audio tools  : {', '.join(report['audio_tools']) if report['audio_tools'] else 'sounddevice / winsound'}")
    print(f"  QML UI       : {'OK' if report['qml_ok'] else 'ERROR: ' + str(report.get('qml_error', ''))}")
    return exit_code


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Olhar AAC — Offline webcam eye-gaze communicator")
    parser.add_argument("--check", action="store_true", help="Run non-GUI environment & QML diagnostics and exit")
    parser.add_argument("--json", action="store_true", help="Output --check diagnostics as JSON")
    args, qt_args = parser.parse_known_args(argv)

    base_dir = Path(__file__).resolve().parent.parent
    if args.check:
        return run_diagnostics(base_dir, as_json=args.json)

    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow

    from .controller import AppController, CameraPreviewProvider
    from .platform_utils import SleepInhibitor, configure_qt_platform

    configure_qt_platform()

    app = QGuiApplication([sys.argv[0], *qt_args])
    app.setApplicationName("Olhar")
    app.setOrganizationName("OlharAAC")
    if sys.platform.startswith("linux"):
        app.setDesktopFileName("olhar-aac")

    inhibitor = SleepInhibitor()
    inhibitor.acquire()

    preview_provider = CameraPreviewProvider()
    controller = AppController(base_dir, preview_provider, parent=app)

    engine = QQmlApplicationEngine()
    engine.addImageProvider("preview", preview_provider)
    engine.rootContext().setContextProperty("ctrl", controller)

    qml_file = Path(__file__).resolve().parent / "qml" / "Main.qml"
    engine.load(str(qml_file))

    if not engine.rootObjects():
        inhibitor.release()
        print("[Olhar] Erro ao carregar Main.qml", file=sys.stderr)
        return 1

    root = engine.rootObjects()[0]
    if isinstance(root, QQuickWindow):
        controller.attach_window(root)

    def _on_quit() -> None:
        controller.shutdown()
        inhibitor.release()

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    app.aboutToQuit.connect(_on_quit)
    controller.start()
    rc = app.exec()
    del engine
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
