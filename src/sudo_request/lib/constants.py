from __future__ import annotations

from pathlib import Path

from sudo_request.lib.platform import platform_paths

_paths = platform_paths()

APP_NAME = "sudo-request"
SOCKET_DIR = Path("/var/run/sudo-request")
SOCKET_PATH = SOCKET_DIR / "sudo-request.sock"
ACTIVE_STATE_PATH = SOCKET_DIR / "active-request.json"
INSTALL_PREFIX = Path("/usr/local/libexec/sudo-request")
BIN_PATH = Path("/usr/local/bin/sudo-request")

DROPIN_DIR = _paths.dropin_dir
DROPIN_PATH = DROPIN_DIR / "sudo-request-broad"
DAEMON_LOG = _paths.daemon_audit_log
DAEMON_LOG_DIR = _paths.daemon_log_dir
DAEMON_STDOUT_LOG = _paths.daemon_stdout_log
DAEMON_STDERR_LOG = _paths.daemon_stderr_log
SERVICE_DESCRIPTOR = _paths.service_descriptor
SERVICE_KIND = _paths.service_kind
PLATFORM_NAME = _paths.name

EXIT_TIMEOUT = 124
EXIT_POLICY_BLOCK = 125
EXIT_DENIED = 126
EXIT_DAEMON_FAILURE = 127