#!/usr/bin/env bash
# kan-agent-watch installer.
#
# Copies the watcher and helpers into PREFIX, creates the config directory and a
# config.toml from the example when absent, installs the brief template, and (on Linux
# with a systemd user session) installs and starts the user timer.
#
# All paths default under $HOME, so you can test an install with HOME=/tmp/somewhere.
set -euo pipefail

SRC=$(cd "$(dirname "$0")" && pwd)
PREFIX="$HOME/.local/bin"
CONFIG_DIR="$HOME/.config/kan-agent-watch"
STATE_DIR="$HOME/.local/state/kan-agent-watch"
INTERVAL=60
WITH_SYSTEMD=1
DRY=0

usage() {
  cat <<'EOF'
usage: install.sh [options]
  --prefix DIR       where to install kan-agent-watch and its helpers (default: ~/.local/bin)
  --config-dir DIR   config directory (default: ~/.config/kan-agent-watch)
  --state-dir DIR    state/lock/brief directory (default: ~/.local/state/kan-agent-watch)
  --interval SEC     timer interval in seconds (default: 60)
  --no-systemd       do not install or start the systemd user timer
  --dry-run          print actions without executing them
  -h, --help         show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --config-dir) CONFIG_DIR="$2"; shift 2 ;;
    --state-dir) STATE_DIR="$2"; shift 2 ;;
    --interval) INTERVAL="$2"; shift 2 ;;
    --no-systemd) WITH_SYSTEMD=0; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

run() {
  if [ "$DRY" = 1 ]; then
    printf '+'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found: Python 3.11+ is required" >&2
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  if ! python3 -c 'import tomli' >/dev/null 2>&1; then
    echo "warning: Python 3.11+ not found. Install Python 3.11+ or the 'tomli' package, otherwise the watcher will not start." >&2
  fi
fi

run mkdir -p "$PREFIX" "$CONFIG_DIR" "$STATE_DIR" "$HOME/kan-agent-workspace"
run install -m 755 "$SRC/bin/kan-agent-watch" "$PREFIX/kan-agent-watch"
run install -m 755 "$SRC/bin/card-worktree" "$PREFIX/card-worktree"
run install -m 755 "$SRC/bin/card-agent" "$PREFIX/card-agent"

if [ -f "$CONFIG_DIR/config.toml" ]; then
  echo "keeping existing $CONFIG_DIR/config.toml"
else
  run install -m 600 "$SRC/config/config.toml.example" "$CONFIG_DIR/config.toml"
  echo "created $CONFIG_DIR/config.toml (edit [kan] before running)"
fi

if [ -f "$CONFIG_DIR/kan.env" ]; then
  echo "keeping existing $CONFIG_DIR/kan.env"
else
  run install -m 600 "$SRC/config/kan.env.example" "$CONFIG_DIR/kan.env"
  echo "created $CONFIG_DIR/kan.env (add KAN_API_TOKEN)"
fi

if [ -f "$CONFIG_DIR/brief.md.tmpl" ]; then
  echo "keeping existing $CONFIG_DIR/brief.md.tmpl"
else
  run install -m 644 "$SRC/templates/brief.md.tmpl" "$CONFIG_DIR/brief.md.tmpl"
  echo "installed $CONFIG_DIR/brief.md.tmpl (edit to fit your protocol and language)"
fi

if [ -f "$CONFIG_DIR/followup.md.tmpl" ]; then
  echo "keeping existing $CONFIG_DIR/followup.md.tmpl"
else
  run install -m 644 "$SRC/templates/followup.md.tmpl" "$CONFIG_DIR/followup.md.tmpl"
  echo "installed $CONFIG_DIR/followup.md.tmpl (short brief for resumed sessions)"
fi

# Hermes skill: the default orchestrator command preloads -s kan-board-operations.
SKILL_SRC="$SRC/skills/kan-board-operations/SKILL.md"
SKILL_DEST="$CONFIG_DIR/skills/kan-board-operations/SKILL.md"
run mkdir -p "$(dirname "$SKILL_DEST")"
if [ -f "$SKILL_DEST" ]; then
  echo "keeping existing $SKILL_DEST"
else
  run install -m 644 "$SKILL_SRC" "$SKILL_DEST"
  echo "installed $SKILL_DEST"
fi
hermes_home="${HERMES_HOME:-$HOME/.hermes}"
if [ -d "$hermes_home/skills" ]; then
  hermes_skill="$hermes_home/skills/productivity/kan-board-operations/SKILL.md"
  if [ -f "$hermes_skill" ]; then
    echo "keeping existing Hermes skill $hermes_skill"
  else
    run mkdir -p "$(dirname "$hermes_skill")"
    run install -m 644 "$SKILL_SRC" "$hermes_skill"
    echo "installed Hermes skill $hermes_skill"
  fi
else
  echo "Hermes not detected under $hermes_home: skill template available at $SKILL_DEST"
fi

if [ "$WITH_SYSTEMD" = 1 ]; then
  if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    run mkdir -p "$unit_dir"
    if [ "$DRY" = 1 ]; then
      echo "+ render $unit_dir/kan-agent-watch.service and kan-agent-watch.timer (interval ${INTERVAL}s)"
    else
      sed -e "s|@WATCHER@|$PREFIX/kan-agent-watch|g" -e "s|@CONFIG@|$CONFIG_DIR/config.toml|g" \
        "$SRC/systemd/kan-agent-watch.service.in" > "$unit_dir/kan-agent-watch.service"
      sed -e "s|@INTERVAL@|$INTERVAL|g" \
        "$SRC/systemd/kan-agent-watch.timer.in" > "$unit_dir/kan-agent-watch.timer"
    fi
    run systemctl --user daemon-reload
    run systemctl --user enable --now kan-agent-watch.timer
    echo "systemd user timer enabled (every ${INTERVAL}s); next trigger appears in: systemctl --user list-timers kan-agent-watch.timer"
  else
    echo "systemd user session not available: timer not installed."
    echo "Run periodically instead, e.g.: $PREFIX/kan-agent-watch --config $CONFIG_DIR/config.toml"
  fi
fi

cat <<EOF

Installed kan-agent-watch v0.2.0
  watcher:  $PREFIX/kan-agent-watch
  helpers:  $PREFIX/card-worktree, $PREFIX/card-agent
  config:   $CONFIG_DIR/config.toml
  env:      $CONFIG_DIR/kan.env
  template: $CONFIG_DIR/brief.md.tmpl
  skill:    $CONFIG_DIR/skills/kan-board-operations/SKILL.md (Hermes protocol skill)
  workdir:  $HOME/kan-agent-workspace (orchestrator cwd and worktrees; configurable)

kan-agent-watch by Wahid Rouhli: https://www.wahidrouhli.com

Next steps:
  1. put your kan.bn API token in $CONFIG_DIR/kan.env (mode 600)
  2. edit [kan] in $CONFIG_DIR/config.toml (workspace slug, trigger emails, orchestrator account)
  3. review $CONFIG_DIR/brief.md.tmpl (instructions your orchestrator reads)
  4. check:  $PREFIX/kan-agent-watch --config $CONFIG_DIR/config.toml --check
  5. observe: $PREFIX/kan-agent-watch --config $CONFIG_DIR/config.toml --dry-run
     then remove the DRY_RUN marker in $STATE_DIR to go live.
EOF
