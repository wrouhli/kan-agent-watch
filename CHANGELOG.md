# Changelog

All notable changes to kan-agent-watch are documented here.

## Unreleased

- README opens on the problem it solves: Kan webhooks do not cover comments.

## 0.2.0

- Session reuse (`[sessions]`): the orchestrator, the coder and the reviewer each keep one
  session per card, resumed on every round. Each agent compacts by its own rules, or
  earlier with `max_context_tokens`. Off for existing configs. See [docs/SESSIONS.md](docs/SESSIONS.md).
- `bin/card-agent`: launcher that remembers and resumes Claude Code, Codex and Hermes
  sessions; also usable alone.
- `templates/followup.md.tmpl`: short brief for resumed sessions.
- New placeholders `{{session_rules}}` and `{{full_brief}}`.
- README: the clone command uses the real repository URL.

- README and docs position kan-agent-watch as the self-hosted companion for the
  open-source Kan ([kanbn/kan](https://github.com/kanbn/kan)), with a self-hosted setup
  section in the install guide.
- Shipped Hermes Kan protocol skill
  (`skills/kan-board-operations/SKILL.md`), installed by `install.sh` into the config dir
  and into `~/.hermes/skills/productivity/kan-board-operations/` when Hermes is present
  (existing skill kept).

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
