from __future__ import annotations

import html
import os
import subprocess
from pathlib import Path

from sudo_request.lib.platform import PlatformPaths


class LaunchdService:
    def __init__(self, paths: PlatformPaths) -> None:
        self.paths = paths

    @property
    def descriptor_path(self) -> Path:
        return self.paths.service_descriptor

    def doctor_label(self) -> str:
        return "launchd plist"

    def install(self, executable: Path) -> None:
        plist = self.descriptor_path
        plist.write_text(render_launchd_plist(executable, self.paths), encoding="utf-8")
        os.chown(plist, 0, 0)
        os.chmod(plist, 0o644)
        subprocess.run(["/bin/launchctl", "bootout", "system", str(plist)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        subprocess.run(["/bin/launchctl", "bootstrap", "system", str(plist)], check=False)

    def uninstall(self) -> None:
        plist = self.descriptor_path
        subprocess.run(["/bin/launchctl", "bootout", "system", str(plist)], check=False)
        plist.unlink(missing_ok=True)


def render_launchd_plist(executable: Path, paths: PlatformPaths) -> str:
    program = html.escape(str(executable), quote=True)
    stdout_log = html.escape(str(paths.daemon_stdout_log), quote=True)
    stderr_log = html.escape(str(paths.daemon_stderr_log), quote=True)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>dev.sudo-request.daemon</string>
  <key>ProgramArguments</key>
  <array>
    <string>{program}</string>
    <string>daemon</string>
    <string>--foreground</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>{stdout_log}</string>
  <key>StandardErrorPath</key>
  <string>{stderr_log}</string>
</dict>
</plist>
"""