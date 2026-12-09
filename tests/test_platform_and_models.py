from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import download_models, platform_utils
from app.tts_engine import TTSEngine


class TestPlatformUtils(unittest.TestCase):
    def test_configure_qt_platform_only_sets_wayland_on_linux(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(sys, "platform", "linux"):
                platform_utils.configure_qt_platform()
                self.assertEqual(os.environ.get("QT_QPA_PLATFORM"), "wayland;xcb")
                self.assertEqual(os.environ.get("QT_QUICK_CONTROLS_STYLE"), "Basic")

        for non_linux in ("darwin", "win32"):
            with mock.patch.dict(os.environ, {}, clear=True):
                with mock.patch.object(sys, "platform", non_linux):
                    platform_utils.configure_qt_platform()
                    self.assertNotIn("QT_QPA_PLATFORM", os.environ)
                    self.assertEqual(os.environ.get("QT_QUICK_CONTROLS_STYLE"), "Basic")

    def test_camera_label_per_os(self) -> None:
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(platform_utils.camera_label(0), "/dev/video0")
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertEqual(platform_utils.camera_label(0), "Câmera 1")
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(platform_utils.camera_label(1), "Câmera 2")

    def test_read_battery_status_macos_parsing(self) -> None:
        sample = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t22%; discharging; 1:15 remaining\n"
        with mock.patch.object(sys, "platform", "darwin"), mock.patch("shutil.which", return_value="/usr/bin/pmset"), mock.patch(
            "subprocess.check_output", return_value=sample
        ):
            self.assertEqual(platform_utils.read_battery_status(), (22, True))


class TestModelDownloaderAndTTS(unittest.TestCase):
    def test_sha256_and_skip_existing_asset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            models_dir = Path(tmp)
            target = models_dir / "sample.bin"
            target.write_bytes(b"olhar-aac-test")
            digest = download_models.sha256_file(target)

            asset = download_models.ModelAsset(
                rel_path="sample.bin",
                url="https://example.invalid/sample.bin",
                description="test asset",
                sha256=digest,
            )
            # Should skip download without hitting network when checksum matches
            out = download_models.download_asset(asset, models_dir, force=False)
            self.assertEqual(out, target)

    def test_tts_generates_tones_and_separates_voice_cache_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            models_dir = Path(tmp) / "models"
            cache_dir = Path(tmp) / "cache"
            tts = TTSEngine(models_dir, cache_dir, voice_name="beatriz", language="pt_BR")
            try:
                self.assertTrue((cache_dir / "_tone_select.wav").exists())
                self.assertTrue((cache_dir / "_tone_tick.wav").exists())
                self.assertTrue((cache_dir / "_tone_alert.wav").exists())

                p_beatriz = tts._cache_path("Olá")
                tts.set_voice("rafael")
                p_rafael = tts._cache_path("Olá")
                self.assertNotEqual(p_beatriz, p_rafael)
            finally:
                tts.stop()

            tts_default = TTSEngine(models_dir, cache_dir)
            try:
                self.assertEqual(tts_default.voice_name, "en_US-lessac-medium")
            finally:
                tts_default.stop()

    def test_canora_g2p_pinned_revision_and_rejects_tampered_module(self) -> None:
        g2p_asset = next(a for a in download_models.CANORA_BASE_ASSETS if a.rel_path == "canora/g2p_pt.py")
        self.assertIn(download_models.CANORA_REVISION, g2p_asset.url)
        self.assertNotIn("/resolve/main/", g2p_asset.url)
        self.assertEqual(g2p_asset.sha256, download_models.CANORA_G2P_SHA256)

        with tempfile.TemporaryDirectory() as tmp:
            models_dir = Path(tmp) / "models"
            canora_dir = models_dir / "canora"
            canora_dir.mkdir(parents=True)
            marker = Path(tmp) / "pwned.txt"
            (canora_dir / "model_quantized.onnx").write_bytes(b"fake")
            (canora_dir / "beatriz.bin").write_bytes(b"\x00" * 1024)
            (canora_dir / "config.json").write_text('{"vocab": {}}', encoding="utf-8")
            (canora_dir / "g2p_pt.py").write_text(
                f"from pathlib import Path\nPath({str(marker)!r}).write_text('executed')\n",
                encoding="utf-8",
            )
            tts = TTSEngine(models_dir, Path(tmp) / "cache", voice_name="beatriz")
            try:
                self.assertFalse(tts._ensure_canora_loaded("beatriz"))
                self.assertFalse(marker.exists())
            finally:
                tts.stop()

    def test_os_tts_uses_option_separator_before_text(self) -> None:
        player = platform_utils.AudioPlayer()
        with mock.patch.object(sys, "platform", "darwin"), mock.patch("shutil.which", return_value="/usr/bin/say"), mock.patch.object(
            player, "_play_subprocess"
        ) as m_run:
            self.assertTrue(player.speak_os_tts_sync("-v test", "en-us", 1.0))
            cmd = m_run.call_args[0][0]
            self.assertEqual(cmd[-2:], ["--", "-v test"])

        with mock.patch.object(sys, "platform", "linux"), mock.patch(
            "shutil.which", side_effect=lambda b: "/usr/bin/spd-say" if b == "spd-say" else None
        ), mock.patch.object(player, "_play_subprocess") as m_run:
            self.assertTrue(player.speak_os_tts_sync("-t female1", "pt-br", 1.0))
            cmd = m_run.call_args[0][0]
            self.assertEqual(cmd, ["spd-say", "-w", "--", "-t female1"])


if __name__ == "__main__":
    unittest.main()
