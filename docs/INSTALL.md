# Install

## Prerequisites

| Requirement | Notes |
| --- | --- |
| Python 3.11+ | Uses `tomllib`. On Python 3.9/3.10 install the `tomli` package (`pip install tomli`) and the watcher falls back to it automatically. |
| bash, git, curl | `curl` is the HTTP client towards Kan on purpose (see [ARCHITECTURE.md](ARCHITECTURE.md#why-curl)). |
| A Kan API token | Workspace member key for hosted [kan.bn](https://kan.bn) or self-hosted [kanbn/kan](https://github.com/kanbn/kan). The watcher only reads; a read-capable member key is enough. Create it in Kan (workspace settings, API keys) and keep it in a mode-600 env file. See the [Kan docs](https://docs.kan.bn). |
| An orchestrator CLI | Hermes Agent by default. Anything that accepts a file path works: Claude Code, Codex, a shell script. See [ORCHESTRATORS.md](ORCHESTRATORS.md). |
| Optional execution agents | Claude Code, Codex, or another CLI, plus git repositories the orchestrator will work on. See [EXECUTORS.md](EXECUTORS.md). |
| Optional systemd | Linux with a systemd user session for the built-in timer. Else use cron or launchd. |

## Installer

```sh
git clone <repo-url> kan-agent-watch
cd kan-agent-watch
./install.sh
```

What the installer does, in order:

1. copies `bin/kan-agent-watch` and `bin/card-worktree` to `~/.local/bin` (mode 755);
2. creates `~/.config/kan-agent-watch/config.toml` from the example if it does not exist (mode 600);
3. creates `~/.config/kan-agent-watch/kan.env` from the example if it does not exist (mode 600);
4. installs `brief.md.tmpl` to `~/.config/kan-agent-watch/brief.md.tmpl` if it does not exist;
5. installs the Hermes skill template to `~/.config/kan-agent-watch/skills/kan-board-operations/SKILL.md`
   and, when `~/.hermes/skills` exists, also to `~/.hermes/skills/productivity/kan-board-operations/SKILL.md`
   unless a skill of that name is already there;
6. creates the work directory `~/kan-agent-workspace` (orchestrator cwd and card worktrees);
7. renders and starts the systemd user units `kan-agent-watch.service` / `kan-agent-watch.timer`
   in `~/.config/systemd/user/` (skipped when systemd is unavailable or `--no-systemd`).

Re-running the installer keeps existing config, env file and template untouched, and
refreshes the two binaries and the timer definition.

### Installer options

| Option | Default | Effect |
| --- | --- | --- |
| `--prefix DIR` | `~/.local/bin` | Where `kan-agent-watch` and `card-worktree` are installed. |
| `--config-dir DIR` | `~/.config/kan-agent-watch` | Config, env file and template directory. |
| `--state-dir DIR` | `~/.local/state/kan-agent-watch` | State directory created at install time. |
| `--interval SEC` | `60` | systemd timer interval (`OnUnitActiveSec`). |
| `--no-systemd` | off | Do not create or start the systemd timer. |
| `--dry-run` | off | Print every action without executing it. |

Sandbox test of an install without touching your real environment:

```sh
HOME=/tmp/kaw-sandbox ./install.sh --no-systemd
HOME=/tmp/kaw-sandbox /tmp/kaw-sandbox/.local/bin/kan-agent-watch \
  --config /tmp/kaw-sandbox/.config/kan-agent-watch/config.toml --check
```

## After installing

1. Put the Kan token in `~/.config/kan-agent-watch/kan.env` (`KAN_API_TOKEN=...`, mode 600).
   `KAN_BASE_URL` is optional if `[kan].base_url` is set in the config.
2. Edit `~/.config/kan-agent-watch/config.toml`: workspace slug, ready list prefixes,
   trigger user emails, orchestrator account email, orchestrator command.
3. Review `~/.config/kan-agent-watch/brief.md.tmpl`: this is the instruction text your
   orchestrator reads. Placeholders are covered in [TEMPLATE.md](TEMPLATE.md).
4. Check and observe:

   ```sh
   ~/.local/bin/kan-agent-watch --config ~/.config/kan-agent-watch/config.toml --check
   ~/.local/bin/kan-agent-watch --config ~/.config/kan-agent-watch/config.toml --dry-run
   ```

   `--check` validates config, token presence, template and workspace without printing
   the token. `--dry-run` logs `event=dry_run_would_trigger` lines and never launches
   anything.
5. Go live: if you started a dry-run, remove the `DRY_RUN` marker file from the state
   directory (the systemd timer never passes `--dry-run`; a leftover marker keeps it in
   observation mode on purpose). Watch `~/.local/state/kan-agent-watch/events.log`.

## Pointing at a self-hosted Kan

kan-agent-watch uses the Kan REST API (`/api/v1`), the routes exposed by the open-source
[kanbn/kan](https://github.com/kanbn/kan) app. For a self-hosted instance:

1. Set `[kan].base_url` to your instance origin, without the `/api/v1` suffix
   (`https://kan.your-domain.example`).
2. Create an API key in your Kan workspace settings and put it in `kan.env`
   (`KAN_API_TOKEN=...`).
3. Keep the default brief template or adapt it; it is deployment-agnostic.

Nothing else changes: same config keys, same watcher, same orchestrator command. The
hosted [kan.bn](https://kan.bn) service uses the same API, so one config works for both
deployments; deployment and API setup for the open-source app are in the
[Kan documentation](https://docs.kan.bn).

## systemd user timer

```sh
systemctl --user list-timers kan-agent-watch.timer
systemctl --user status kan-agent-watch.service
journalctl --user -u kan-agent-watch.service -n 50
systemctl --user stop kan-agent-watch.timer      # pause polling
systemctl --user start kan-agent-watch.timer     # resume
```

The service is `Type=oneshot` with `TimeoutStartSec=90`; one tick takes a few seconds.
Each tick is guarded by an internal `flock` on `<state_dir>/watch.lock`, so overlapping
ticks (slow network, manual run during a timer tick) exit silently.

## macOS and systems without systemd

Use `runner = "subprocess"` in `[orchestrator]` (the `auto` runner already falls back to
it when systemd is absent). The orchestrator runs detached, logs to `<brief>.log`, and
liveness is tracked by the pid stored in each lock.

Schedule the watcher every 60 seconds with launchd, for example
`~/Library/LaunchAgents/com.example.kan-agent-watch.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.example.kan-agent-watch</string>
  <key>StartInterval</key><integer>60</integer>
  <key>ProgramArguments</key><array>
    <string>/Users/YOU/.local/bin/kan-agent-watch</string>
    <string>--config</string>
    <string>/Users/YOU/.config/kan-agent-watch/config.toml</string>
  </array>
</dict></plist>
```

or cron:

```cron
* * * * * ~/.local/bin/kan-agent-watch --config ~/.config/kan-agent-watch/config.toml
```

## Manual install (no installer)

Copy the two files from `bin/` somewhere on your `PATH`, copy
`config/config.toml.example` to `~/.config/kan-agent-watch/config.toml`, copy
`templates/brief.md.tmpl` next to it, create the env file and the work directory, then
schedule the command above. The installer only automates exactly this.

## Upgrade

```sh
cd kan-agent-watch && git pull && ./install.sh
```

Binaries and the systemd units are refreshed; your config, env file, template, state and
locks stay untouched. Restart the timer only if `--interval` changed (the installer runs
`daemon-reload` and `enable --now`, which is enough when it was already active).

## Uninstall

```sh
systemctl --user disable --now kan-agent-watch.timer
rm -f ~/.config/systemd/user/kan-agent-watch.{service,timer}
systemctl --user daemon-reload
rm -f ~/.local/bin/kan-agent-watch ~/.local/bin/card-worktree
```

Your config, state directory, Kan cards and git worktrees are left in place; delete them
manually once you no longer need the cursors and locks.
