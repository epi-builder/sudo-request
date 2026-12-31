#!/usr/bin/env bash
# Install sudo-request from this checkout on macOS (launchd) or Linux (systemd).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="${HOME}/.local/bin:${PATH}"
cd "$ROOT"
uv sync
sudo env PATH="${PATH}" uv run sudo-request install
sudo-request doctor