from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from sudo_request.app.cli.ipc_commands import IPCRequest, ipc_request
from sudo_request.app.cli.output import print_error
from sudo_request.app.cli.run import command_run
from sudo_request.lib.constants import BIN_PATH, DAEMON_LOG_DIR, EXIT_DAEMON_FAILURE, EXIT_POLICY_BLOCK, INSTALL_PREFIX, SOCKET_PATH
from sudo_request.lib.daemon_ready import wait_for_daemon_socket
from sudo_request.lib.security.sudoers import cleanup_broad_rule
from sudo_request.lib.service import service_manager


def command_update_itself(source: str | None = None, window_seconds: int = 30, ipc_request_func: IPCRequest = ipc_request) -> int:
    try:
        cmd = update_itself_command(source)
    except Exception as exc:
        print_error("policy_block", exit_code=EXIT_POLICY_BLOCK, action="update_itself", message=str(exc))
        return EXIT_POLICY_BLOCK
    return command_run(cmd, window_seconds, ipc_request_func)


def install_tool() -> int:
    if os.geteuid() != 0:
        print("install must be run with sudo/root", file=sys.stderr)
        return EXIT_DAEMON_FAILURE
    if INSTALL_PREFIX.exists():
        shutil.rmtree(INSTALL_PREFIX)
    copy_install_tree(INSTALL_PREFIX)
    os.chown(INSTALL_PREFIX, 0, 0)
    for path in INSTALL_PREFIX.rglob("*"):
        try:
            os.chown(path, 0, 0)
        except PermissionError:
            pass
    normalize_install_prefix_permissions(INSTALL_PREFIX)
    BIN_PATH.parent.mkdir(parents=True, exist_ok=True)
    python_path = installed_python_path()
    wrapper = (
        "#!/bin/sh\n"
        f"export PYTHONPATH={INSTALL_PREFIX / 'src'}${{PYTHONPATH:+:$PYTHONPATH}}\n"
        f"exec {python_path} -m sudo_request \"$@\"\n"
    )
    BIN_PATH.write_text(wrapper, encoding="utf-8")
    os.chown(BIN_PATH, 0, 0)
    os.chmod(BIN_PATH, 0o755)
    daemon_code = install_daemon(BIN_PATH)
    if daemon_code != 0:
        return daemon_code
    service = service_manager()
    print(f"installed sudo-request files: {INSTALL_PREFIX}")
    print(f"installed PATH wrapper: {BIN_PATH}")
    print(f"installed daemon ({service.doctor_label()}): {service.descriptor_path}")
    print("")
    print("Next:")
    print("  sudo-request init")
    print("  sudo-request doctor")
    print("  sudo-request run -- /bin/echo ok")
    return 0


def project_root() -> Path:
    return Path(__file__).resolve().parents[4]


def package_root() -> Path:
    return Path(__file__).resolve().parents[2]


def is_source_checkout(root: Path) -> bool:
    return (root / "pyproject.toml").exists() and (root / "src" / "sudo_request").is_dir()


def copy_install_tree(destination: Path) -> None:
    source_root = project_root()
    ignore = shutil.ignore_patterns(".venv", "__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache", "dist", "build", "*.egg-info")
    if is_source_checkout(source_root):
        shutil.copytree(source_root, destination, ignore=ignore)
        return

    package_destination = destination / "src" / "sudo_request"
    package_destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(package_root(), package_destination, ignore=ignore)


def resolve_update_source(source: str | None = None) -> Path:
    source_root = Path(source).expanduser().resolve(strict=False) if source else project_root()
    if source_root == INSTALL_PREFIX:
        raise ValueError("update-itself needs a source checkout; run from the repo or pass --source")
    if not (source_root / "pyproject.toml").exists():
        raise ValueError(f"source checkout is missing pyproject.toml: {source_root}")
    if not (source_root / "src" / "sudo_request").is_dir():
        raise ValueError(f"source checkout is missing src/sudo_request: {source_root}")
    return source_root


def update_itself_command(source: str | None = None, python: str | None = None) -> list[str]:
    source_root = resolve_update_source(source)
    python_executable = python or sys.executable
    env_prefix = f"PYTHONPATH={source_root / 'src'}"
    sudo_bin = shutil.which("sudo") or "/usr/bin/sudo"
    env_bin = shutil.which("env") or "/usr/bin/env"
    return [sudo_bin, env_bin, env_prefix, python_executable, "-m", "sudo_request", "install"]


def install_daemon(executable: Path | None = None) -> int:
    if os.geteuid() != 0:
        print("install-daemon must be run with sudo/root", file=sys.stderr)
        return EXIT_DAEMON_FAILURE
    executable = executable or Path(sys.argv[0]).resolve(strict=False)
    DAEMON_LOG_DIR.mkdir(parents=True, exist_ok=True)
    service = service_manager()
    service.install(executable)
    print(f"installed {service.descriptor_path}")
    if not wait_for_daemon_socket(SOCKET_PATH):
        print(f"warning: daemon socket not ready after install: {SOCKET_PATH}", file=sys.stderr)
        return EXIT_DAEMON_FAILURE
    return 0


def uninstall_daemon() -> int:
    if os.geteuid() != 0:
        print("uninstall-daemon must be run with sudo/root", file=sys.stderr)
        return EXIT_DAEMON_FAILURE
    service = service_manager()
    service.uninstall()
    cleanup_broad_rule()
    print("uninstalled sudo-request daemon")
    return 0


def normalize_install_prefix_permissions(root: Path) -> None:
    os.chmod(root, 0o755)
    for path in root.rglob("*"):
        if not path.is_dir():
            continue
        try:
            os.chmod(path, 0o755)
        except PermissionError:
            pass


def installed_python_path() -> str:
    for candidate in (Path("/opt/homebrew/bin/python3"), Path("/usr/local/bin/python3"), Path("/usr/bin/python3")):
        if candidate.exists():
            return str(candidate)
    found = shutil.which("python3")
    return found or sys.executable


def uninstall_tool() -> int:
    if os.geteuid() != 0:
        print("uninstall must be run with sudo/root", file=sys.stderr)
        return EXIT_DAEMON_FAILURE
    uninstall_daemon()
    BIN_PATH.unlink(missing_ok=True)
    if INSTALL_PREFIX.exists():
        shutil.rmtree(INSTALL_PREFIX)
    print("removed sudo-request installed files and PATH wrapper")
    return 0