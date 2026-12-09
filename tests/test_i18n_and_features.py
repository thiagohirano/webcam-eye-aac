from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from app import download_models, platform_utils
from app.aac_logic import AlphabeticalHalvesKeyboard, PhrasesStore
from app.eye_tracker import CalibrationData, EyeTracker
from app.i18n import LocaleManager
from app.tts_engine import TTSEngine


class TestI18nSystem(unittest.TestCase):
    def test_all_builtin_locales_satisfy_schema_and_key_parity(self) -> None:
        mgr = LocaleManager()
        self.assertEqual(mgr.code, "en_US")
        langs = mgr.available_languages()
        codes = [x["code"] for x in langs]
        self.assertEqual(codes[0], "en_US")
        self.assertIn("pt_BR", codes)
        self.assertIn("en_US", codes)
        self.assertIn("es_ES", codes)

        ref_pack = mgr.get_pack("en_US")
        ref_ui_keys = set(ref_pack.ui.keys())
        required_presets = {"hospital_traqueo", "hospital_geral", "casa"}
        required_home_screens = {"yesno", "urgente", "keyboard", "conversa"}

        for code in codes:
            pack = mgr.get_pack(code)
            self.assertEqual(set(pack.ui.keys()), ref_ui_keys, f"UI key mismatch in locale {code}")
            self.assertGreater(len(pack.alphabet_left), 0, f"Empty alphabet_left in {code}")
            self.assertGreater(len(pack.alphabet_right), 0, f"Empty alphabet_right in {code}")
            self.assertGreater(len(pack.base_words), 10, f"Too few base_words in {code}")
            self.assertEqual(
                {it.get("screen") for it in pack.home_items},
                required_home_screens,
                f"Home items screens mismatch in {code}",
            )
            self.assertTrue(
                required_presets.issubset(set(pack.presets.keys())),
                f"Missing required presets in {code}",
            )
            self.assertEqual(len(pack.missions), 10, f"Expected 10 guided missions in {code}")
            self.assertGreater(len(pack.default_voices), 0, f"Missing default_voices in {code}")
            for preset_id, cards in pack.presets.items():
                self.assertGreater(len(cards), 10, f"Preset {preset_id} too small in {code}")
                for card in cards:
                    self.assertTrue(card.get("id") and card.get("label") and card.get("speak") and card.get("category"))

    def test_pluggable_custom_locale_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            extra = Path(tmp) / "locales"
            extra.mkdir()
            custom = {
                "code": "fr_FR",
                "name": "Français",
                "espeak_voice": "fr",
                "alphabet_left": list("ABCDEFGHIJKL"),
                "alphabet_right": list("MNOPQRSTUVWXYZ"),
                "base_words": [["BONJOUR", 40], ["MERCI", 35]],
                "ui": {"screen_home": "MENU PRINCIPAL FR", "btn_calibrate": "Calibrer"},
                "home_items": [],
                "yesno": {"yes_label": "OUI", "yes_speak": "Oui", "no_label": "NON", "no_speak": "Non"},
                "presets_meta": [{"id": "casa", "label": "Maison"}],
                "presets": {"casa": [{"id": "h1", "label": "AIDE", "speak": "Aidez-moi", "category": "urgente"}]},
                "missions": [],
                "default_voices": [{"id": "fr_FR-upmc-medium", "label": "UPMC (FR)", "engine": "piper"}],
            }
            (extra / "fr_FR.json").write_text(json.dumps(custom), encoding="utf-8")

            mgr = LocaleManager(extra_dirs=[extra])
            self.assertIn("fr_FR", [x["code"] for x in mgr.available_languages()])
            self.assertTrue(mgr.set_language("fr_FR"))
            self.assertEqual(mgr.t("screen_home"), "MENU PRINCIPAL FR")
            # Missing key falls back cleanly to en_US / pt_BR without crashing
            self.assertNotEqual(mgr.t("btn_history"), "btn_history")


class TestMultiLangKeyboardAndPhrases(unittest.TestCase):
    def test_keyboard_switches_alphabet_and_dictionary_per_language(self) -> None:
        mgr = LocaleManager()
        with tempfile.TemporaryDirectory() as tmp:
            kb = AlphabeticalHalvesKeyboard(Path(tmp) / "learned_pt.json")
            en = mgr.get_pack("en_US")
            kb.set_language_config(
                learned_path=Path(tmp) / "learned_en.json",
                alphabet_left=en.alphabet_left,
                alphabet_right=en.alphabet_right,
                base_words=en.base_words,
                labels={
                    "space": en.ui["kb_space"],
                    "speak_phrase": en.ui["kb_speak_phrase"],
                    "backspace": en.ui["kb_backspace"],
                    "home": en.ui["kb_home"],
                    "home_sub": en.ui["kb_home_sub"],
                    "words_badge": en.ui["kb_words_badge"],
                    "actions_badge": en.ui["kb_actions_badge"],
                },
            )
            _, right = kb.get_halves()
            self.assertEqual(right[-1]["label"], "Z")  # No Ç in English
            kb.text = "PA"
            kb.reset_to_root()
            left, _ = kb.get_halves()
            words = [x["label"] for x in left if x["kind"] == "word"]
            self.assertIn("PAIN", words)

            es = mgr.get_pack("es_ES")
            kb.set_language_config(
                learned_path=Path(tmp) / "learned_es.json",
                alphabet_left=es.alphabet_left,
                alphabet_right=es.alphabet_right,
                base_words=es.base_words,
                labels={"space": es.ui["kb_space"]},
            )
            _, right_es = kb.get_halves()
            self.assertIn("Ñ", [x["label"] for x in right_es])

    def test_phrase_edit_export_and_import(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PhrasesStore(Path(tmp) / "phrases.json")
            card = store.add_custom_phrase("chamar médico", "Pode chamar o médico?", "urgente")
            self.assertIsNotNone(card)
            assert card is not None
            self.assertTrue(store.update_phrase(card.id, "chamar fisio", "Preciso de fisioterapia.", "conversa"))
            updated = next(c for c in store.cards if c.id == card.id)
            self.assertEqual(updated.label, "CHAMAR FISIO")
            self.assertEqual(updated.category, "conversa")

            export_path = Path(tmp) / "backup.json"
            store.export_to_json(export_path)
            self.assertTrue(export_path.exists())

            store2 = PhrasesStore(Path(tmp) / "phrases2.json")
            imported_count = store2.import_from_json(export_path, merge=False)
            self.assertEqual(imported_count, len(store.cards))
            self.assertTrue(any(c.label == "CHAMAR FISIO" for c in store2.cards))

            bad_file = Path(tmp) / "bad.json"
            bad_file.write_text('{"not": "a list"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                store2.import_from_json(bad_file)


class TestQuickCenterAndTTS(unittest.TestCase):
    def test_quick_center_recalibration_shifts_span_and_saves(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cal_path = Path(tmp) / "cal.json"
            tracker = EyeTracker(model_path=Path(tmp) / "m.task", calibration_path=cal_path)
            tracker.calibration = CalibrationData(
                center_x=0.0, center_y=0.0, left_x=-0.20, right_x=0.20, up_y=-0.16, down_y=0.14, calibrated=True
            )
            tracker.start_calibration_step("quick_center")
            for _ in range(10):
                tracker._cal_samples.append((0.05, -0.02, 0.36, 0.30, 2.0, -5.0))
            ok, count = tracker.finish_calibration_step()
            self.assertTrue(ok)
            self.assertEqual(count, 10)
            self.assertAlmostEqual(tracker.calibration.center_x, 0.05, places=4)
            self.assertAlmostEqual(tracker.calibration.left_x, -0.15, places=4)
            self.assertAlmostEqual(tracker.calibration.right_x, 0.25, places=4)
            self.assertAlmostEqual(tracker.calibration.up_y, -0.18, places=4)
            self.assertTrue(cal_path.exists())

    def test_tts_speed_and_community_piper_voice_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp) / "models"
            models.mkdir()
            (models / "en_US-custom-medium.onnx").write_bytes(b"fake-onnx")
            (models / "en_US-custom-medium.onnx.json").write_text("{}", encoding="utf-8")
            tts = TTSEngine(models, Path(tmp) / "cache", language="en_US", espeak_voice="en-us")
            try:
                voices = tts.available_voices("en_US")
                ids = [v["id"] for v in voices]
                self.assertIn("en_US-custom-medium", ids)

                p1 = tts._cache_path("Hello")
                tts.set_speed(1.25)
                p2 = tts._cache_path("Hello")
                self.assertNotEqual(p1, p2)

                # prewarm_background eagerly preloads the active neural model even with empty/cached phrases
                preload_done = threading.Event()
                with mock.patch.object(tts, "_preload_active_backend", side_effect=preload_done.set):
                    tts.prewarm_background([])
                    self.assertTrue(preload_done.wait(timeout=2.0))
            finally:
                tts.stop()

    def test_os_tts_and_windows_alert_volume(self) -> None:
        player = platform_utils.AudioPlayer()
        with mock.patch.object(sys, "platform", "darwin"), mock.patch("shutil.which", return_value="/usr/bin/say"), mock.patch.object(
            player, "_play_subprocess"
        ) as m_run:
            self.assertTrue(player.speak_os_tts_sync("Hello", "en-us", 1.1))
            cmd = m_run.call_args[0][0]
            self.assertEqual(cmd[0], "say")
            self.assertEqual(cmd[-1], "Hello")

        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(
            platform_utils, "_windows_ensure_alert_volume"
        ) as m_win:
            platform_utils.ensure_alert_volume(0.92)
            m_win.assert_called_once_with(0.92)

    def test_download_cancel_event(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            asset = download_models.ModelAsset(
                rel_path="x.bin", url="https://example.invalid/x.bin", description="x"
            )
            cancel = threading.Event()
            cancel.set()
            with self.assertRaises(download_models.DownloadCancelled):
                download_models._download_asset_list([asset], Path(tmp), cancel_event=cancel, quiet=True)


class TestHeadlessQMLAndController(unittest.TestCase):
    def test_qml_loads_cleanly_and_switches_languages(self) -> None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine

        from app.controller import AppController, CameraPreviewProvider

        app = QGuiApplication.instance() or QGuiApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            # Reuse real QML file from repo
            qml_path = Path(__file__).resolve().parent.parent / "app" / "qml" / "Main.qml"
            provider = CameraPreviewProvider()
            ctrl = AppController(base, provider)
            try:
                # True first launch should open onboarding wizard
                self.assertTrue(ctrl.onboardingOpen)
                ctrl.finishOnboarding("")
                self.assertFalse(ctrl.onboardingOpen)

                engine = QQmlApplicationEngine()
                warnings: list[str] = []
                engine.warnings.connect(lambda ws: warnings.extend(str(w.toString()) for w in ws))
                engine.addImageProvider("preview", provider)
                engine.rootContext().setContextProperty("ctrl", ctrl)
                engine.load(str(qml_path))

                self.assertTrue(len(engine.rootObjects()) > 0, f"QML failed to load: {warnings}")
                self.assertEqual(warnings, [], f"QML warnings: {warnings}")

                # Default language is en_US, with live switching en_US -> pt_BR -> es_ES -> en_US
                self.assertEqual(ctrl.language, "en_US")
                self.assertEqual(ctrl.screenTitle, "MAIN MENU")
                self.assertEqual(ctrl.ui["btn_calibrate"], "Calibrate")

                ctrl.setLanguage("pt_BR")
                self.assertEqual(ctrl.language, "pt_BR")
                self.assertEqual(ctrl.screenTitle, "MENU PRINCIPAL")
                self.assertEqual(ctrl.ui["btn_calibrate"], "Calibrar")

                ctrl.setLanguage("es_ES")
                self.assertEqual(ctrl.language, "es_ES")
                self.assertEqual(ctrl.screenTitle, "MENÚ PRINCIPAL")

                ctrl.setLanguage("en_US")
                self.assertEqual(ctrl.language, "en_US")
                self.assertEqual(ctrl.screenTitle, "MAIN MENU")

                # Quick center & repeat last phrase
                ctrl.startQuickCenterCalibration()
                self.assertTrue(ctrl.calActive)
                self.assertFalse(ctrl.calIsOptional)
                ctrl.cancelCalibration()
                self.assertFalse(ctrl.calActive)

                ctrl.setSpeechSpeed(1.2)
                self.assertAlmostEqual(ctrl.speechSpeed, 1.2)

                # Default unlock mode (blink_or_other), switching modes, manual unlock & tabbed settings modal
                self.assertEqual(ctrl.unlockMode, "blink_or_other")
                self.assertEqual(ctrl.tracker.unlock_mode, "blink_or_other")
                ctrl.setCaregiverOpen(True)
                ctrl.setUnlockMode("neutral")
                self.assertEqual(ctrl.unlockMode, "neutral")
                self.assertEqual(ctrl.tracker.unlock_mode, "neutral")
                ctrl.setUnlockMode("double_blink")
                ctrl.setDoubleBlinkWindowMs(1500)
                self.assertEqual(ctrl.unlockMode, "double_blink")
                self.assertEqual(ctrl.doubleBlinkWindowMs, 1500)
                self.assertEqual(ctrl.tracker.unlock_mode, "double_blink")
                self.assertEqual(ctrl.tracker.double_blink_window_ms, 1500)
                ctrl.unlockSelection()
                self.assertFalse(ctrl.awaitingUnlock)
                ctrl.setUnlockMode("neutral")
                ctrl.setCaregiverOpen(False)
                self.assertEqual(warnings, [], f"QML warnings after interactions: {warnings}")

                del engine
            finally:
                ctrl.shutdown()

            # Verify unlock_mode and double_blink_window_ms persist across restarts
            ctrl2 = AppController(base, CameraPreviewProvider())
            try:
                self.assertEqual(ctrl2.unlockMode, "neutral")
                self.assertEqual(ctrl2.doubleBlinkWindowMs, 1500)
                self.assertEqual(ctrl2.tracker.unlock_mode, "neutral")
            finally:
                ctrl2.shutdown()
        _ = app

    def test_cli_check_diagnostics_json(self) -> None:
        import io
        from contextlib import redirect_stdout

        from app.main import run_diagnostics

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_diagnostics(Path(__file__).resolve().parent.parent, as_json=True)
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertTrue(parsed["qml_ok"])
        self.assertIn("en_US", [x["code"] for x in parsed["locales"]])


if __name__ == "__main__":
    unittest.main()
