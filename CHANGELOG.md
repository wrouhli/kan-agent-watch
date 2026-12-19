# Changelog

All notable changes to kan-agent-watch are documented here.

## Unreleased

- README and docs position kan-agent-watch as the self-hosted companion for the
  open-source Kan ([kanbn/kan](https://github.com/kanbn/kan)), with a self-hosted setup
  section in the install guide.
- Shipped Hermes Kan protocol skill template
  (`templates/hermes/kan-board-operations/SKILL.md`), installed by `install.sh` into the
  config dir and into `~/.hermes/skills/productivity/kan-board-operations/` when Hermes
  is present (existing skill kept).

## 0.1.0

Initial public release.

### Added

- `bin/kan-agent-watch`: config-driven watcher polling kan.bn ready lists and launching
  one orchestrator session per card.
  - trigger rules: any activity from `trigger_user_emails`, or orchestrator
    creation/move of a card into a ready list; anti-loop guard for orchestrator comments
    and other members; quiet window for orchestrator-placed cards;
  - per-card activity cursors, per-card locks, dead-lock recovery (systemd unit or pid),
    legacy lock expiry;
  - parallel orchestrator sessions with `max_parallel` and per-board
    `max_board_parallel`; `wait_session` / `wait_board` waiting with cursors preserved;
  - pluggable orchestrator command (`{brief}` / `{home}` placeholders), `systemd` or
    `subprocess` runner (`auto` selection), configurable path and unit prefix;
  - unique session titles passed to the brief template;
  - dry-run mode (`--dry-run` or `DRY_RUN` marker), `--check` self-test, `--version`;
  - event log (`events.log`) with stable event names.
- `bin/card-worktree`: idempotent per-card git worktree helper, serialized with `flock`
  when available and a portable atomic `mkdir` spin lock otherwise (macOS).
- `templates/brief.md.tmpl`: default orchestrator contract (session naming, protocol
  steps, mandatory git isolation, lock removal).
- `config/config.toml.example` and `config/kan.env.example`.
- `install.sh`: installs binaries, config, env file, template, work dir and systemd user
  timer; options `--prefix`, `--config-dir`, `--state-dir`, `--interval`, `--no-systemd`,
  `--dry-run`.
- Documentation set in `docs/` (install, configuration, architecture, orchestrators,
  executors, template, operations, troubleshooting, security), README, examples
  (complete Hermes config, French brief template), CONTRIBUTING, SECURITY.
- Offline test suite (`tests/`, unittest): trigger rules, quiet window, session titles,
  template rendering, brief contract, systemd/subprocess liveness, 3-session concurrency
  with board cap, dry-run, `card-worktree` scenarios.
