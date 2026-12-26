# kan-agent-watch documentation

Start with the [README](../README.md) for the overview and the quick install. This folder
holds the detailed guides:

| Guide | What it covers |
| --- | --- |
| [INSTALL.md](INSTALL.md) | Prerequisites, installer options, systemd, cron/launchd, manual install, upgrade, uninstall. |
| [CONFIGURATION.md](CONFIGURATION.md) | Every `config.toml` key: type, default, effect, examples. |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Tick lifecycle, trigger rules, cursors, locks, concurrency, event log, failure modes. |
| [ORCHESTRATORS.md](ORCHESTRATORS.md) | Connecting Hermes, Claude Code, Codex or any CLI as the orchestrator; brief contract; adapting the template. |
| [EXECUTORS.md](EXECUTORS.md) | Running execution agents (Claude Code, Codex, others) safely in per-card git worktrees. |
| [SESSIONS.md](SESSIONS.md) | One session per card and role: resume, compaction, fresh starts, limits. |
| [TEMPLATE.md](TEMPLATE.md) | Brief template syntax, every placeholder, writing your own protocol. |
| [OPERATIONS.md](OPERATIONS.md) | Day-to-day running: monitoring, state files, lock recovery, dry-run, backups, upgrades. |
| [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | Symptom-based fixes: nothing triggers, waits, API errors, runner issues, session titles. |
| [SECURITY.md](SECURITY.md) | Token handling, trust boundary, prompt injection from card content, least privilege. |

Example files live in [`examples/`](../examples): a French brief template and a complete
Hermes configuration. The generic Hermes skill (Kan board protocol) is in
[`skills/kan-board-operations/SKILL.md`](../skills/kan-board-operations/SKILL.md)
and is installed by `install.sh`. Minimal config reference:
[`config/config.toml.example`](../config/config.toml.example).

---

_kan-agent-watch is built and maintained by [Wahid Rouhli](https://www.wahidrouhli.com),
consultant digital & IA à Casablanca._
