from __future__ import annotations

import unittest
from pathlib import Path

from sudo_request.lib.platform import _DARWIN, _LINUX
from sudo_request.lib.service.launchd import render_launchd_plist
from sudo_request.lib.service.systemd import render_systemd_unit


class ServiceRenderTests(unittest.TestCase):
    def test_render_launchd_plist_contains_program_arguments(self) -> None:
        plist = render_launchd_plist(Path("/usr/local/bin/sudo-request"), _DARWIN)
        self.assertIn("<string>/usr/local/bin/sudo-request</string>", plist)
        self.assertIn("<string>daemon</string>", plist)
        self.assertIn("<string>--foreground</string>", plist)
        self.assertIn("<key>KeepAlive</key>", plist)
        self.assertIn(str(_DARWIN.daemon_stdout_log), plist)

    def test_render_systemd_unit_contains_exec_start(self) -> None:
        unit = render_systemd_unit(Path("/usr/local/bin/sudo-request"), _LINUX)
        self.assertIn("ExecStart=/usr/local/bin/sudo-request daemon --foreground", unit)
        self.assertIn(f"StandardOutput=append:{_LINUX.daemon_stdout_log}", unit)
        self.assertIn("WantedBy=multi-user.target", unit)


if __name__ == "__main__":
    unittest.main()