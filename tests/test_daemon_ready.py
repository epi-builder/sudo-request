from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sudo_request.lib.daemon_ready import wait_for_daemon_socket


class DaemonReadyTests(unittest.TestCase):
    def test_wait_for_daemon_socket_returns_true_when_present(self) -> None:
        with TemporaryDirectory() as tmp:
            sock = Path(tmp) / "sudo-request.sock"
            sock.touch()

            with patch("sudo_request.lib.daemon_ready.time.sleep"):
                self.assertTrue(wait_for_daemon_socket(sock, timeout_seconds=1.0))

    def test_wait_for_daemon_socket_times_out(self) -> None:
        with TemporaryDirectory() as tmp:
            sock = Path(tmp) / "missing.sock"
            with patch("sudo_request.lib.daemon_ready.time.sleep"):
                self.assertFalse(wait_for_daemon_socket(sock, timeout_seconds=0.3, poll_interval=0.1))


if __name__ == "__main__":
    unittest.main()