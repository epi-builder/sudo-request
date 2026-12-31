# Platform Support

`sudo-request` supports **macOS** and **Linux** (including WSL). User-level behavior
(Telegram config, CLI `run`, IPC protocol) is the same on both platforms.

## What differs by OS

| Area | macOS | Linux |
|------|-------|-------|
| Broad sudo drop-in | `/private/etc/sudoers.d/sudo-request-broad` | `/etc/sudoers.d/sudo-request-broad` |
| Daemon logs | `/Library/Logs/sudo-request/` | `/var/log/sudo-request/` |
| Root daemon service | launchd plist `dev.sudo-request.daemon` | systemd unit `dev.sudo-request.daemon.service` |
| Unix socket peer UID | `getpeereid` or `LOCAL_PEERCRED` | `SO_PEERCRED` |
| `visudo` | `/usr/sbin/visudo` (resolved at runtime) | same |

Shared paths (all platforms):

- IPC socket: `/var/run/sudo-request/sudo-request.sock`
- Install tree: `/usr/local/libexec/sudo-request`
- PATH wrapper: `/usr/local/bin/sudo-request`
- User config: `~/.config/sudo-request/`

## Code layout

- `src/sudo_request/lib/platform.py` — path tables and `darwin` / `linux` detection
- `src/sudo_request/lib/service/launchd.py` — macOS daemon install
- `src/sudo_request/lib/service/systemd.py` — Linux daemon install
- `src/sudo_request/lib/constants.py` — re-exports current host paths

Other Unix variants are not supported until a service manager and sudoers layout
are defined explicitly.

## Install from checkout

macOS and Linux use the same flow:

```bash
scripts/install-from-source.sh
```

Or:

```bash
sudo uv run sudo-request install
```