from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from sudo_request.app.daemon import watchdog
from sudo_request.app.daemon.state import DaemonState
from tests.helpers import sample_lifecycle


class DaemonWatchdogTests(unittest.TestCase):
    def test_watchdog_cleanup_failure_sends_critical_alert(self) -> None:
        state = DaemonState()
        self.assertTrue(state.begin(sample_lifecycle("one")))
        alert = Mock()
        expired = Mock()

        with patch.object(watchdog, "close_broad_window", return_value=False):
            with patch.object(watchdog, "append_jsonl"):
                watchdog.watchdog_cleanup(state, "one", alert, expired)

        expired.assert_not_called()
        alert.assert_called_once()
        self.assertEqual(alert.call_args.args[1], "watchdog")
        self.assertEqual(alert.call_args.args[2], "one")
        self.assertIsNone(state.active_request)

    def test_watchdog_cleanup_success_expires_and_clears_request(self) -> None:
        state = DaemonState()
        self.assertTrue(state.begin(sample_lifecycle("one")))
        alert = Mock()
        expired = Mock()

        with patch.object(watchdog, "close_broad_window", return_value=True):
            with patch.object(watchdog, "append_jsonl") as audit:
                watchdog.watchdog_cleanup(state, "one", alert, expired)

        expired.assert_called_once()
        self.assertEqual(expired.call_args.args[2], "WINDOW EXPIRED")
        self.assertEqual(expired.call_args.args[1]["request_id"], "one")
        alert.assert_not_called()
        audit.assert_called_once()
        self.assertEqual(audit.call_args.args[1], "window_watchdog_cleanup")
        self.assertIsNone(state.active_request)

    def test_notification_failure_does_not_keep_window_or_request_active(self) -> None:
        state = DaemonState()
        state.begin(sample_lifecycle("one"))
        with patch.object(watchdog, "close_broad_window", return_value=True) as close:
            with patch.object(watchdog, "append_jsonl") as audit:
                watchdog.watchdog_cleanup(state, "one", Mock(), Mock(side_effect=RuntimeError("offline")))
        close.assert_called_once()
        self.assertIsNone(state.active_request)
        self.assertEqual(audit.call_args.args[1], "telegram_status_update_failed")

    def test_stale_timer_does_not_close_another_request_window(self) -> None:
        state = DaemonState()
        state.begin(sample_lifecycle("two"))
        expired = Mock()
        with patch.object(watchdog, "close_broad_window") as close:
            watchdog.watchdog_cleanup(state, "one", Mock(), expired)
        close.assert_not_called()
        expired.assert_not_called()
        self.assertEqual(state.active_request_id, "two")


if __name__ == "__main__":
    unittest.main()
