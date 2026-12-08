from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pomodoro.core.idle_tracker import IdleFocusTracker, format_idle_minutes
from pomodoro.settings import Settings


class TestIdleTracker(unittest.TestCase):
    def test_format_idle_minutes(self) -> None:
        self.assertEqual(format_idle_minutes(30), 1)
        self.assertEqual(format_idle_minutes(180), 3)
        self.assertEqual(format_idle_minutes(260), 4)

    def test_mid_round_return_trigger_and_cap(self) -> None:
        fake_idle = [0.0]
        tracker = IdleFocusTracker(
            enabled_getter=lambda: True,
            threshold_seconds_getter=lambda: 180,
            idle_seconds_provider=lambda: fake_idle[0],
        )

        # User active
        self.assertIsNone(tracker.poll_running(True, max_seconds=60))

        # User away >= 180s, rises to 245s
        fake_idle[0] = 185.0
        self.assertIsNone(tracker.poll_running(True, max_seconds=200))
        fake_idle[0] = 245.0
        self.assertIsNone(tracker.poll_running(True, max_seconds=200))

        # User moves mouse (< 2s idle): triggers return event, capped to max_seconds=200
        fake_idle[0] = 0.2
        ev = tracker.poll_running(True, max_seconds=200)
        self.assertEqual(ev, {"kind": "mid_round", "idle_seconds": 200})

        # Subsequent ticks do not re-trigger without another long away period
        self.assertIsNone(tracker.poll_running(True, max_seconds=220))

    def test_offline_exempt_suppresses_same_round_until_reset(self) -> None:
        fake_idle = [210.0]
        tracker = IdleFocusTracker(
            enabled_getter=lambda: True,
            threshold_seconds_getter=lambda: 180,
            idle_seconds_provider=lambda: fake_idle[0],
        )

        # Away then back -> first trigger
        self.assertIsNone(tracker.poll_running(True, max_seconds=300))
        fake_idle[0] = 0.5
        ev1 = tracker.poll_running(True, max_seconds=300)
        self.assertIsNotNone(ev1)

        # User says "keep focus (I'm using paper/iPad)"
        tracker.mark_offline_exempt()
        self.assertTrue(tracker.offline_exempt)

        # Goes idle again for 5 minutes and returns -> suppressed
        fake_idle[0] = 300.0
        self.assertIsNone(tracker.poll_running(True, max_seconds=600))
        fake_idle[0] = 0.1
        self.assertIsNone(tracker.poll_running(True, max_seconds=600))
        self.assertIsNone(tracker.check_on_focus_zero(elapsed_seconds=600))

        # New round resets exemption
        tracker.reset_round()
        self.assertFalse(tracker.offline_exempt)
        fake_idle[0] = 190.0
        self.assertIsNotNone(tracker.check_on_focus_zero(elapsed_seconds=1500))

    def test_at_finish_pending_and_disabled_behavior(self) -> None:
        fake_idle = [420.0]
        enabled = [True]
        tracker = IdleFocusTracker(
            enabled_getter=lambda: enabled[0],
            threshold_seconds_getter=lambda: 180,
            idle_seconds_provider=lambda: fake_idle[0],
        )

        ev = tracker.check_on_focus_zero(elapsed_seconds=300)
        self.assertEqual(ev, {"kind": "at_finish", "idle_seconds": 300})

        # When active at finish -> None
        fake_idle[0] = 10.0
        self.assertIsNone(tracker.check_on_focus_zero(elapsed_seconds=1500))

        # When feature disabled -> None even if idle >= threshold
        enabled[0] = False
        fake_idle[0] = 500.0
        self.assertIsNone(tracker.poll_running(True, max_seconds=600))
        self.assertIsNone(tracker.check_on_focus_zero(elapsed_seconds=1500))

    def test_settings_defaults_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            s_path = Path(td) / "settings.json"
            sec_path = Path(td) / "secrets.json"
            s = Settings(path=s_path, secrets_path=sec_path)
            self.assertTrue(s.idle_check_enabled)
            self.assertEqual(s.idle_threshold_minutes, 3)

            s.update_many({"idle_check_enabled": False, "idle_threshold_minutes": 10})
            s2 = Settings(path=s_path, secrets_path=sec_path)
            self.assertFalse(s2.idle_check_enabled)
            self.assertEqual(s2.idle_threshold_minutes, 10)


if __name__ == "__main__":
    unittest.main()
