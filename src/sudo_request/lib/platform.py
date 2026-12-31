from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path


class UnsupportedPlatformError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class PlatformPaths:
    name: str
    dropin_dir: Path
    daemon_log_dir: Path
    daemon_audit_log: Path
    daemon_stdout_log: Path
    daemon_stderr_log: Path
    service_descriptor: Path
    service_kind: str  # "launchd" | "systemd"


_DARWIN = PlatformPaths(
    name="darwin",
    dropin_dir=Path("/private/etc/sudoers.d"),
    daemon_log_dir=Path("/Library/Logs/sudo-request"),
    daemon_audit_log=Path("/Library/Logs/sudo-request/daemon-audit.jsonl"),
    daemon_stdout_log=Path("/Library/Logs/sudo-request/stdout.log"),
    daemon_stderr_log=Path("/Library/Logs/sudo-request/stderr.log"),
    service_descriptor=Path("/Library/LaunchDaemons/dev.sudo-request.daemon.plist"),
    service_kind="launchd",
)

_LINUX = PlatformPaths(
    name="linux",
    dropin_dir=Path("/etc/sudoers.d"),
    daemon_log_dir=Path("/var/log/sudo-request"),
    daemon_audit_log=Path("/var/log/sudo-request/daemon-audit.jsonl"),
    daemon_stdout_log=Path("/var/log/sudo-request/stdout.log"),
    daemon_stderr_log=Path("/var/log/sudo-request/stderr.log"),
    service_descriptor=Path("/etc/systemd/system/dev.sudo-request.daemon.service"),
    service_kind="systemd",
)

_PLATFORM: PlatformPaths | None = None


def detect_platform_name() -> str:
    if sys.platform == "darwin":
        return "darwin"
    if sys.platform.startswith("linux"):
        return "linux"
    raise UnsupportedPlatformError(f"unsupported platform: {sys.platform!r} (supported: darwin, linux)")


def platform_paths() -> PlatformPaths:
    global _PLATFORM
    if _PLATFORM is None:
        name = detect_platform_name()
        _PLATFORM = _DARWIN if name == "darwin" else _LINUX
    return _PLATFORM


def reset_platform_cache_for_tests() -> None:
    global _PLATFORM
    _PLATFORM = None