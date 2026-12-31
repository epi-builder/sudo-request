from __future__ import annotations

import time
from pathlib import Path

from sudo_request.lib.constants import SOCKET_PATH


def wait_for_daemon_socket(socket_path: Path = SOCKET_PATH, timeout_seconds: float = 20.0, poll_interval: float = 0.15) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if socket_path.exists():
            return True
        time.sleep(poll_interval)
    return False