from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.eye_tracker import CalibrationData, EyeTracker, OneEuroFilter


class TestOneEuroFilter(unittest.TestCase):
    def test_smooths_jitter_and_tracks_step(self) -> None:
        f = OneEuroFilter(min_cutoff=1.5, beta=0.8)
        self.assertEqual(f(0.0, 0.0), 0.0)
        # Small jitter stays heavily damped
        v1 = f(0.05, 0.05)
        self.assertLess(abs(v1), 0.04)
        # Large saccade converges quickly
        t = 0.05
        val = v1
        for _ in range(10):
            t += 0.05
            val = f(1.0, t)
        self.assertGreater(val, 0.85)
        f.reset()
        self.assertEqual(f(-0.5, 2.0), -0.5)


class TestCalibrationData(unittest.TestCase):
    def test_save_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cal.json"
            cal = CalibrationData(center_x=0.04, left_x=-0.22, right_x=0.25, calibrated=True)
            cal.save(p)
            loaded = CalibrationData.load(p)
            self.assertTrue(loaded.calibrated)
            self.assertAlmostEqual(loaded.center_x, 0.04)
            self.assertAlmostEqual(loaded.left_x, -0.22)
            self.assertAlmostEqual(loaded.right_x, 0.25)


class TestEyeTrackerGestures(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.fired: list[str] = []
        self.aborts: list[tuple[str, float]] = []
        self.unlock_events: list[str] = []
        self.tracker = EyeTracker(
            model_path=Path(self._tmp.name) / "missing.task",
            calibration_path=Path(self._tmp.name) / "cal.json",
            on_gesture=self.fired.append,
            on_dwell_abort=lambda d, p: self.aborts.append((d, p)),
            on_unlock_event=self.unlock_events.append,
        )
        self.tracker.dwell_ms = 600

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_normalize_center_and_extremes(self) -> None:
        c = self.tracker.calibration
        nx, ny, nb = self.tracker.normalize(c.center_x, c.center_y, c.ear_open, c.blink_open)
        self.assertAlmostEqual(nx, 0.0, places=4)
        self.assertAlmostEqual(ny, 0.0, places=4)
        self.assertAlmostEqual(nb, 0.0, places=4)

        nx_l, _, _ = self.tracker.normalize(c.left_x, c.center_y, c.ear_open, c.blink_open)
        nx_r, _, _ = self.tracker.normalize(c.right_x, c.center_y, c.ear_open, c.blink_open)
        self.assertAlmostEqual(nx_l, -1.0, places=4)
        self.assertAlmostEqual(nx_r, 1.0, places=4)

    def test_dwell_fires_gesture_and_requires_neutral_return(self) -> None:
        self.tracker.unlock_mode = "neutral"
        t = 1.0
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left"])

        # Holding left past cooldown should NOT re-fire until eyes return to neutral
        for _ in range(50):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left"])

        # Returning to center unlocks next gesture
        t += 0.05
        self.tracker.update_gestures(nx=0.0, ny=0.0, nb=0.0, ear=0.35, now=t)
        t += 0.30
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left", "right"])

    def test_natural_blink_pauses_dwell_without_resetting(self) -> None:
        t = 1.0
        # Build ~50% progress looking right
        for _ in range(6):
            t += 0.05
            direction, prog = self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(direction, "right")
        self.assertGreater(prog, 0.35)

        # Brief 200ms blink preserves progress
        for _ in range(4):
            t += 0.05
            b_dir, b_prog = self.tracker.update_gestures(nx=0.0, ny=0.0, nb=1.0, ear=0.10, now=t)
        self.assertEqual(b_dir, "right")
        self.assertAlmostEqual(b_prog, prog, places=2)

    def test_paused_blocks_gestures(self) -> None:
        self.tracker.paused = True
        t = 1.0
        for _ in range(25):
            t += 0.05
            direction, prog = self.tracker.update_gestures(nx=-1.0, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(direction, "center")
        self.assertEqual(prog, 0.0)
        self.assertEqual(self.fired, [])

    def test_default_blink_or_other_side_unlock(self) -> None:
        self.assertEqual(self.tracker.unlock_mode, "blink_or_other")
        t = 1.0

        # Select left
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left"])
        self.assertTrue(self.tracker._needs_neutral)

        # Staying on left does NOT re-fire
        for _ in range(30):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left"])

        # Single blink while still looking left unlocks and lets left fire again!
        for _ in range(3):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=1.0, ear=0.10, now=t)
        t += 0.05
        self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.unlock_events, ["unlocked"])
        self.assertFalse(self.tracker._needs_neutral)

        t += 0.22
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left", "left"])
        self.assertTrue(self.tracker._needs_neutral)

        # Looking to the OTHER side (right) without blinking unlocks immediately and fires right!
        t += 0.36
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left", "left", "right"])

    def test_blink_or_other_blocks_immediate_up_and_supports_widescreen_ear(self) -> None:
        self.tracker.calibration.ear_open = 0.53
        self.tracker.up_dwell_ms = 900
        t = 1.0

        # Select left
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.50, now=t)
        self.assertEqual(self.fired, ["left"])

        # Immediate Look-UP right after left MUST NOT unlock (prevents accidental return to Home!)
        t += 0.40
        for _ in range(25):
            t += 0.05
            self.tracker.update_gestures(nx=0.0, ny=-1.0, nb=0.0, ear=0.50, now=t)
        self.assertEqual(self.fired, ["left"])

        # Resting cleanly in center (>=0.20s) then looking UP works deliberately
        for _ in range(6):
            t += 0.05
            self.tracker.update_gestures(nx=0.0, ny=0.0, nb=0.0, ear=0.50, now=t)
        for _ in range(22):
            t += 0.05
            self.tracker.update_gestures(nx=0.0, ny=-1.0, nb=0.0, ear=0.50, now=t)
        self.assertEqual(self.fired, ["left", "up"])

        # Quick blink on 16:9 camera (ear drops from 0.53 to 0.27 with nb=0.80) unlocks cleanly
        t += 0.30
        for _ in range(3):
            t += 0.05
            self.tracker.update_gestures(nx=0.0, ny=0.0, nb=0.80, ear=0.27, now=t)
        t += 0.05
        self.tracker.update_gestures(nx=0.0, ny=0.0, nb=0.05, ear=0.50, now=t)
        self.assertFalse(self.tracker._needs_neutral)

    def test_double_blink_unlocks_without_returning_to_center(self) -> None:
        self.tracker.unlock_mode = "double_blink"
        self.tracker.double_blink_window_ms = 1200
        t = 1.0

        # First selection: look left
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left"])
        self.assertTrue(self.tracker._needs_neutral)

        # Returning to center alone does NOT unlock in double_blink mode
        for _ in range(10):
            t += 0.05
            self.tracker.update_gestures(nx=0.0, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertTrue(self.tracker._needs_neutral)

        # Still looking left: blink #1 (close 150ms, open)
        for _ in range(3):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=1.0, ear=0.10, now=t)
        t += 0.05
        self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.unlock_events, ["blink1"])
        self.assertEqual(self.tracker._unlock_blink_count, 1)
        self.assertTrue(self.tracker._needs_neutral)

        # Blink #2 within window (close 150ms, open) -> unlocks!
        t += 0.20
        for _ in range(3):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=1.0, ear=0.10, now=t)
        t += 0.05
        self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.unlock_events, ["blink1", "unlocked"])
        self.assertFalse(self.tracker._needs_neutral)

        # Still looking left without ever re-centering -> fires second "left" after short settle
        t += 0.25
        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=-0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["left", "left"])

    def test_double_blink_window_expiration_and_long_rest_ignored(self) -> None:
        self.tracker.unlock_mode = "double_blink"
        self.tracker.double_blink_window_ms = 1000
        t = 1.0

        for _ in range(15):
            t += 0.05
            self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.fired, ["right"])
        t += 0.30

        # Blink #1
        for _ in range(3):
            t += 0.05
            self.tracker.update_gestures(nx=0.9, ny=0.0, nb=1.0, ear=0.10, now=t)
        t += 0.05
        self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.tracker._unlock_blink_count, 1)

        # Wait past window -> blink #1 expires
        t += 1.20
        self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.tracker._unlock_blink_count, 0)
        self.assertTrue(self.tracker._needs_neutral)

        # Long 1.5s eye rest closure should NOT count as a deliberate blink
        t += 0.05
        self.tracker.update_gestures(nx=0.9, ny=0.0, nb=1.0, ear=0.10, now=t)
        t += 1.50
        self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(self.tracker._unlock_blink_count, 0)
        self.assertTrue(self.tracker._needs_neutral)

    def test_natural_blink_pause_preserved_in_double_blink_mode(self) -> None:
        self.tracker.unlock_mode = "double_blink"
        t = 1.0
        for _ in range(6):
            t += 0.05
            direction, prog = self.tracker.update_gestures(nx=0.9, ny=0.0, nb=0.0, ear=0.35, now=t)
        self.assertEqual(direction, "right")
        self.assertGreater(prog, 0.35)

        for _ in range(4):
            t += 0.05
            b_dir, b_prog = self.tracker.update_gestures(nx=0.0, ny=0.0, nb=1.0, ear=0.10, now=t)
        self.assertEqual(b_dir, "right")
        self.assertAlmostEqual(b_prog, prog, places=2)

    def test_positioning_coach(self) -> None:
        status, _, centered = EyeTracker._evaluate_positioning((0.35, 0.30, 0.30, 0.35), yaw=3.0, low_light=False)
        self.assertEqual(status, "ok")
        self.assertTrue(centered)

        status_night, hint_night, centered_night = EyeTracker._evaluate_positioning(
            (0.35, 0.30, 0.30, 0.35), yaw=2.0, low_light=True
        )
        self.assertEqual(status_night, "ok")
        self.assertTrue(centered_night)
        self.assertIn("Modo Noite", hint_night)

        status_far, _, centered_far = EyeTracker._evaluate_positioning((0.45, 0.40, 0.10, 0.15), yaw=0.0, low_light=False)
        self.assertEqual(status_far, "adjust")
        self.assertFalse(centered_far)


if __name__ == "__main__":
    unittest.main()
