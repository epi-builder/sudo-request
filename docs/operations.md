# Operations Guide

There are two execution surfaces:

- source checkout: usually `uv run sudo-request ...`
- installed copy: `/usr/local/bin/sudo-request`

Initial low-level install requires local sudo/admin authentication:

```bash
sudo uv run sudo-request install
```

With Task:

```bash
task install-source
```

The root install only writes the installed files and launchd daemon. Create the
user-level Telegram approval config separately:

```bash
sudo-request init
```

`init` is safe to rerun. It reports an existing config path, hides any existing
Telegram token value, and lets the user press Enter to keep existing values or
enter replacements.

After the package is published, the same root install can be started from the
published package:

```bash
sudo uvx --from sudo-request sudo-request install
```

With Task:

```bash
task install-package
```

After the tool is installed, prefer approval-based self-update instead of direct
sudo install:

```bash
sudo-request update-itself --source <absolute_path_to_sudo-request_checkout>
```

When running `update-itself` from the source checkout, this also works:

```bash
uv run sudo-request update-itself
```

During self-update, the daemon may restart before the CLI can send its final
close request. This message is acceptable when the sudoers rule is already gone:

```text
sudo-request: error status=daemon_unreachable request_id=<id> action=close_request broad_rule=not_installed error_type=<error> message=<detail>
```

After any install/update, verify:

```bash
sudo-request init
sudo-request status
/usr/bin/sudo -n /usr/bin/id -u
```

With Task:

```bash
task verify-installed
```

Expected closed-window sudo result:

```text
sudo: a password is required
```

`sudo-request doctor` reports missing config, missing token files, and empty
allowed Telegram user lists. A missing user config means the daemon can be
installed and reachable while `sudo-request run` still cannot request approval.

## Agent-Readable Errors

Failures that agents commonly branch on are printed to stderr as key-value
fields:

```text
sudo-request: error status=<code> exit_code=<code> action=<operation> message=<detail>
```

Stable `status` values include `timeout`, `denied`, `policy_block`,
`daemon_unreachable`, `daemon_error`, and `cleanup_failed`. Optional fields such
as `request_id`, `error_type`, `broad_rule`, and `dropin_path` are included when
available.

## Using sudo-request For Sudo Commands

For commands that require root directly, wrap `/usr/bin/sudo` inside the
approved command:

```bash
sudo-request run -- /usr/bin/sudo /path/to/command args...
```

For tools that should run as the user but may call sudo internally, do not add
an outer sudo:

```bash
sudo-request run -- brew upgrade
```

For longer jobs, request a bounded window:

```bash
sudo-request run --window-seconds 120 -- /usr/bin/sudo /path/to/command
```

Prefer absolute paths for root commands.

## Window expiration

When the sudo window expires during a command, the daemon revokes the sudo
exception and marks its Telegram message `WINDOW EXPIRED`. This is the privilege
window deadline, not a command execution timeout: the command is not killed.
A later command exit is not tracked after that request has been cleared.
