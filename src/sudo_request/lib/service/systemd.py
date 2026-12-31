from __future__ import annotations

import os
import subprocess
from pathlib import Path

from sudo_request.lib.platform import PlatformPaths


class SystemdService:
    def __init__(self, paths: PlatformPaths) -> None:
        self.paths = paths

    @property
    def descriptor_path(self) -> Path:
        return self.paths.service_descriptor

    @property
    def unit_name(self) -> str:
        return self.descriptor_path.name

    def doctor_label(self) -> str:
        return "systemd unit"

    def install(self, executable: Path) -> None:
        unit = self.descriptor_path
        unit.write_text(render_systemd_unit(executable, self.paths), encoding="utf-8")
        os.chown(unit, 0, 0)
        os.chmod(unit, 0o644)
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "enable", "--now", self.unit_name], check=True)
        subprocess.run(["systemctl", "restart", self.unit_name], check=True)

    def uninstall(self) -> None:
        subprocess.run(["systemctl", "disable", "--now", self.unit_name], check=False)
        self.descriptor_path.unlink(missing_ok=True)
        subprocess.run(["systemctl", "daemon-reload"], check=False)


def render_systemd_unit(executable: Path, paths: PlatformPaths) -> str:
    return f"""[Unit]
Description=sudo-request approval daemon
After=network-online.target

[Service]
Type=simple
ExecStart={executable} daemon --foreground
Restart=always
RestartSec=2
StandardOutput=append:{paths.daemon_stdout_log}
StandardError=append:{paths.daemon_stderr_log}

[Install]
WantedBy=multi-user.target
"""