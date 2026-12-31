from __future__ import annotations

from pathlib import Path

from sudo_request.lib.platform import PlatformPaths, platform_paths
from sudo_request.lib.service.launchd import LaunchdService
from sudo_request.lib.service.systemd import SystemdService

ServiceManager = LaunchdService | SystemdService


def service_manager(paths: PlatformPaths | None = None) -> ServiceManager:
    paths = paths or platform_paths()
    if paths.service_kind == "launchd":
        return LaunchdService(paths)
    if paths.service_kind == "systemd":
        return SystemdService(paths)
    raise RuntimeError(f"unknown service kind: {paths.service_kind}")