# kan-agent-watch

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Companion for self-hosted Kan](https://img.shields.io/badge/companion-self--hosted%20Kan-6b4fbb)](https://github.com/kanbn/kan)
[![Author: Wahid Rouhli](https://img.shields.io/badge/author-wahidrouhli.com-0b7285)](https://www.wahidrouhli.com)

**Comment on a Kan card, and your AI agent starts working on it.**

kan-agent-watch connects a self-hosted [Kan](https://github.com/kanbn/kan) board to your own
agents: Claude Code, Codex, Hermes Agent, or any CLI. It is small, has no third-party
dependency, and only reads your board.

## The problem it solves

Kan webhooks fire when a card is created, updated, moved, archived, unarchived or deleted.
**They do not fire when someone comments** (checked against the Kan source on 2026-12-31).
If your instructions live in comments, a webhook cannot start your agent.

Polling fixes that, but a naive one-minute loop creates two new problems:

- a second agent starts on a card while the first one is still working;
- the agent answers its own comment, forever.

kan-agent-watch polls for you and handles both: **one lock per card**, and an
**anti-loop guard** that ignores the orchestrator's own comments.

| You do this | What happens |
| --- | --- |
| Comment on a card in the "Ready for agent" list | A session starts, with your comment in its brief |
| Comment again while the agent is working | The comment waits. It is picked up after the session ends, once the card is in the ready list |
| The orchestrator comments on the card | Nothing is triggered |
| The session dies without cleaning up | The lock is released and the next run is told about it |

Long comments are shortened in the brief, so the agent is told to read the full card too.

## The watcher and the skill

Starting an agent is half of the job. It also has to know how to behave on your board, so
the repository ships two parts:

- **The watcher** decides when an agent starts.
- **The skill**, [`kan-board-operations`](skills/kan-board-operations/SKILL.md), tells the
  agent what to do next: read the card and all its activity, move it to "In progress", do
  or delegate the work, comment the result, move it to "In review", release the lock.

`install.sh` installs the skill for Hermes Agent and keeps your own version if you already
have one. With Claude Code or Codex, put the same protocol in your brief or instructions:
see [Orchestrators](docs/ORCHESTRATORS.md). Rename the columns to match your board.

The lock is enforced by code. The skill is written instructions: an agent can still get
them wrong, so keep a human review at the end.

## How it fits together

It speaks the same REST API as the hosted [kan.bn](https://kan.bn) service, so either
deployment works.

The hosted kan.bn service ships its own managed agent features and runs them for you.
Self-hosters run their own agents and need the glue: a dispatcher queue, trigger rules,
locks, parallelism and git isolation. kan-agent-watch is that glue for the open-source
[kanbn/kan](https://github.com/kanbn/kan) edition.

It polls the cards sitting in a "ready for agent" list and, when a card shows work to pick
up, it writes a brief file and launches **one orchestrator session** (Hermes Agent by
default; any CLI through config). The orchestrator reads the brief, applies your protocol,
and dispatches **execution agents** (Claude Code, Codex, other CLIs) inside a dedicated git
worktree per card.

The watcher is **read-only towards Kan**: it only sends GET requests. The orchestrator is
the only one that mutates cards.

```
kan.bn board list ──poll──▶ kan-agent-watch ──brief + lock──▶ orchestrator (Hermes)
                                  │                                  │
                                  │ reads cards, activities          ├─▶ Claude Code
                                  │ locks, cursors, state            ├─▶ Codex
                                  └─ never writes to Kan             └─▶ other CLI
                                       (each in its card's git worktree)
```

## What it handles for you

- **Trigger rules without webhooks.** Kan webhooks do not cover comments, and Kan has no
  global activity feed, so the watcher polls `GET /cards/{id}/activities` per ready card.
  Trigger = any activity by one of your trigger users, or the card entering the ready list
  from the orchestrator account (created there or moved into it).
- **Anti-loop guard.** The orchestrator's own comments and updates never retrigger a card;
  other agent accounts never trigger anything. A card the orchestrator places in the ready
  list waits a short quiet window first (default 45 s) so its setup writes are not mistaken
  for a new trigger.
- **Per-card locks.** A lock file is written before launching the orchestrator and removed
  by the orchestrator when its routine ends. A dead session is detected (systemd unit gone
  or process gone) and its lock is released by the watcher with a note for the next run.
- **Parallelism with limits.** Up to `max_parallel` orchestrator sessions at once, capped
  per Kan board (`max_board_parallel`), so several cards of the same board and repository can
  run in parallel while every card gets its own git worktree.
- **Unique session titles.** The brief carries a ready-to-copy command that renames the
  orchestrator session (`KON-123 · subject (dd/mm hh:mm)`), because one-shot Hermes sessions
  are never auto-titled.
- **One session per card, across rounds.** Comment, move the card back to the ready list, and
  the same orchestrator session continues with a short follow-up brief. The coder and the
  reviewer each keep their own session too. Each agent handles its own
  compaction. See [Sessions](docs/SESSIONS.md).
- **Dry-run mode.** `--dry-run` (or a `DRY_RUN` marker in the state directory) logs what it
  would trigger and never launches anything.
- **Shipped protocol skill.** A generic Hermes skill
  (`skills/kan-board-operations/SKILL.md`, installed by `install.sh`) documents the Kan
  REST routes and the card routine, so the default `-s kan-board-operations` works out of
  the box.
- **Helpers.** `card-worktree` creates or reuses an isolated git worktree per card; the
  brief template tells the orchestrator to work there and never in the shared clone.

## Requirements

- Python 3.11+ (uses `tomllib`; on an older Python install the `tomli` package), bash, git, curl.
- A Kan API token for your workspace (hosted [kan.bn](https://kan.bn) or self-hosted
  [kanbn/kan](https://github.com/kanbn/kan), see the [Kan documentation](https://docs.kan.bn)).
  Read access is enough to poll.
- An orchestrator CLI. The default config assumes
  [Hermes Agent](https://github.com/NousResearch/hermes-agent); anything that accepts a
  file path in its command line works.
- Optional: Claude Code, Codex, or another execution agent CLI, plus Herdr if you want
  supervised background sessions.
- Linux with a systemd user session for the built-in timer. On macOS or without systemd,
  use `runner = "subprocess"` and schedule the watcher with launchd or cron (see below).

## Install

```sh
git clone https://github.com/wrouhli/kan-agent-watch.git
cd kan-agent-watch
./install.sh
```

`install.sh` installs:

- `~/.local/bin/kan-agent-watch`, `~/.local/bin/card-worktree` and `~/.local/bin/card-agent`
- `~/.config/kan-agent-watch/config.toml` (from the example; edit `[kan]`)
- `~/.config/kan-agent-watch/kan.env` (mode 600; put `KAN_API_TOKEN=...` in it)
- `~/.config/kan-agent-watch/brief.md.tmpl` (the instructions your orchestrator reads)
- a work directory `~/kan-agent-workspace` (orchestrator cwd and card worktrees; configurable)
- a systemd user timer running every 60 s (skip with `--no-systemd`; change with
  `--interval SEC`; test an install elsewhere with `HOME=/tmp/sandbox ./install.sh --no-systemd`)

Options: `--prefix DIR`, `--config-dir DIR`, `--state-dir DIR`, `--interval SEC`,
`--no-systemd`, `--dry-run`. Re-running keeps your existing config, env file and template.

Then:

```sh
~/.local/bin/kan-agent-watch --config ~/.config/kan-agent-watch/config.toml --check
~/.local/bin/kan-agent-watch --config ~/.config/kan-agent-watch/config.toml --dry-run
```

`--check` validates config, token presence, template and workspace without printing any
secret. `--dry-run` logs `event=dry_run_would_trigger` lines in
`~/.local/state/kan-agent-watch/events.log` and uses its own state file. Remove the
`DRY_RUN` marker file from the state directory (or stop passing `--dry-run`) to go live.

## Configure

Full commented example: [`config/config.toml.example`](config/config.toml.example).

```toml
[kan]
base_url = "https://kan.example.com"      # or empty + KAN_BASE_URL in kan.env
workspace_slug = "my-workspace"
ready_list_prefixes = ["prêt pour agent", "ready for agent"]
trigger_user_emails = ["you@example.com"] # emails whose activity triggers a card
orchestrator_email = "hermes@example.com" # the orchestrator's Kan account
card_ref_prefix = "KON-"

[watch]
workspace = "~/kan-agent-workspace"       # orchestrator cwd and worktree root parent
max_parallel = 3
max_board_parallel = 1                    # start safe: one card per board

[orchestrator]
command = ["{home}/.local/bin/hermes", "chat", "--query-file", "{brief}", "--oneshot"]
runner = "auto"                           # systemd if available, else subprocess
```

`{brief}` is replaced by the generated brief path in `command`; `{home}` is the user home
directory in paths and command arguments.

Key settings:

| Setting | Meaning |
| --- | --- |
| `trigger_user_emails` | Human accounts whose activity on a ready card launches work. |
| `orchestrator_email` | The orchestrator's Kan account. Only its creation/move of a card into a ready list triggers; its comments never do. |
| `ready_list_prefixes` | Case-insensitive prefixes of the lists polled (`Prêt pour agent`, `Ready for agent`...). |
| `exclude_board_keywords` | Boards skipped by substring (invoice boards, etc.). |
| `quiet_seconds` | Quiet window before an orchestrator-placed card triggers. |
| `max_parallel` / `max_board_parallel` | Orchestrator sessions at once overall / per board. |
| `runner` | `systemd` (one unit per session), `subprocess` (detached process, pid-based liveness), or `auto`. |
| `brief_template` | Path to the instructions file; see placeholders below. |

### Brief template

The brief is rendered from `templates/brief.md.tmpl` (installed to
`~/.config/kan-agent-watch/brief.md.tmpl`). Placeholders use double braces and unknown
ones are left untouched; single braces and `$VARS` stay verbatim, so shell snippets are safe:

`{{card_ref}}`, `{{card_number}}`, `{{card_title}}`, `{{card_public_id}}`, `{{board_name}}`,
`{{board_public_id}}`, `{{ready_list_name}}`, `{{ready_list_public_id}}`, `{{triggered_at}}`,
`{{trigger_count}}`, `{{triggers}}`, `{{lock_path}}`, `{{state_dir}}`, `{{workspace}}`,
`{{session_title}}`, `{{session_title_shell}}`, `{{worktree_helper}}`, `{{worktree_root}}`,
`{{orchestrator_name}}`, `{{home}}`, `{{version}}`.

The default template is written for Hermes and in English. Adapt the wording and language
to your protocol; the orchestrator contract is simple:

1. read the card and all its activity pages;
2. claim the card (move to "In progress", short comment) before long work;
3. do the work in the card's git worktree, launching execution agents there;
4. remove the lock file at the end, success or blocker: that is what allows the next
   automatic trigger on the card.

### Execution agents

The watcher launches the orchestrator only. The brief tells the orchestrator to create a
worktree with the bundled `card-worktree` helper and run execution agents inside it.
[`docs/EXECUTORS.md`](docs/EXECUTORS.md) shows `claude`, `codex` and Herdr (`hc run`)
snippets, plus the rules that keep parallel cards safe (one worktree per card, never the
shared clone, remove the worktree after merge).

## Documentation

Full guides live in [`docs/`](docs/README.md):

- [Install](docs/INSTALL.md): prerequisites, installer options, systemd, cron/launchd, upgrade.
- [Configuration](docs/CONFIGURATION.md): every `config.toml` key.
- [Architecture](docs/ARCHITECTURE.md): tick lifecycle, trigger rules, locks, concurrency, failure modes.
- [Orchestrators](docs/ORCHESTRATORS.md): Hermes, Claude Code, Codex, custom scripts, plus the shipped Hermes Kan skill.
- [Executors](docs/EXECUTORS.md): worktrees and parallel execution agents.
- [Sessions](docs/SESSIONS.md): resuming the same agent sessions from one round to the next.
- [Brief template](docs/TEMPLATE.md): placeholders and writing your own protocol.
- [Operations](docs/OPERATIONS.md): monitoring, state, recovery, backups, upgrades.
- [Troubleshooting](docs/TROUBLESHOOTING.md) and [Security](docs/SECURITY.md).
- [Changelog](CHANGELOG.md), [Contributing](CONTRIBUTING.md), [examples](examples/).

## How a tick works

1. Read `state.json` (per-card activity cursor) and list project boards (boards with a
   ready list, minus excluded keywords).
2. For each card in a ready list, read all activities, keep those newer than the card
   cursor and matching the trigger rules, apply the quiet window, skip cards with a live
   lock; release dead locks (`.dead-*` / `.stale-*` archives keep the trail).
3. Count live orchestrator sessions (`systemctl --user list-units` in systemd mode, live
   pid locks in subprocess mode) and per-board usage from the locks.
4. For the first candidates that fit: render the brief, write the lock, launch the
   orchestrator, advance the card cursor, log `event=trigger`. Candidates that do not fit
   log `event=wait_session` (no free slot) or `event=wait_board` (board cap reached) once,
   and are picked up on a later tick with their cursor intact.
5. Save state.

Events log (`~/.local/state/kan-agent-watch/events.log`) is event-only, no per-tick noise:
`trigger`, `wait_session`, `wait_board`, `wait_lock`, `dead_unit`, `stale_lock`,
`spawn_failed`, `error`, `dry_run_would_trigger`.

Cards are processed in the order returned by the Kan API: cards order inside the ready
list, then board order. There is no cross-board priority field; reorder the list to
prioritise a card inside a board.

## HTTP / API quirks worth knowing

- The watcher calls `GET /boards/{id}?cardView=full`; without `cardView=full` the Kan API
  returns lists with empty `cards` arrays. `cardView=full` can also omit `labels` and
  `members`; trust `GET /cards/{id}` for a single card.
- `GET /cards/{id}/activities` is paginated and uses the key `results`, not `activities`.
  The watcher follows `nextCursor` up to `max_pages`; the newest events can sit on a later
  page.
- HTTP goes through `curl` on purpose: it proved reliable against Cloudflare-fronted Kan
  hosts where some Python HTTP clients got 403 or hung.

## Running without systemd

Set `runner = "subprocess"` in `[orchestrator]`. Liveness comes from the pid stored in each
lock, and sessions log to `<brief>.log` next to the brief. Schedule the watcher with
launchd or cron, for example every minute:

```cron
* * * * * ~/.local/bin/kan-agent-watch --config ~/.config/kan-agent-watch/config.toml
```

The internal `flock` makes overlapping ticks a no-op. On macOS, `watch.lock`,
`systemctl`-free liveness and detached processes all work; pass `--no-systemd` to the
installer.

## Tests

Offline, no network, no paid calls:

```sh
python3 -m unittest discover -s tests -v
```

Covers trigger rules, quiet window, title cap, template rendering, brief contract,
systemd/subprocess liveness, the 3-slot concurrency loop with board cap (5 cards over 4
boards), dry-run, and `card-worktree` against a throwaway git repository (local branch,
origin-only branch, new branch from `origin/main`, idempotence, conflict refusal, 3
concurrent creations, root override).

## Limitations and non-goals

- kan.bn only (REST API shape above). Other trackers would need a small adapter.
- No built-in support for priorities, labels or per-agent routing: that lives in your
  brief template and orchestrator protocol.
- The watcher never writes to Kan and never launches execution agents itself.
- Linux systemd and POSIX shells are the tested environment; Windows is not supported.
- Single watcher per workspace (the flock is per state directory).

## Related

- [kanbn/kan](https://github.com/kanbn/kan): Kan, the open-source Kanban alternative to Trello (AGPLv3)
- [docs.kan.bn](https://docs.kan.bn): Kan documentation, including deployment and API setup
- [kan.bn](https://kan.bn): the hosted Kan service

## Author

Built by [Wahid Rouhli](https://www.wahidrouhli.com), consultant digital & IA à Casablanca:
Kanban automation, agent orchestration and measurable acquisition systems. If this tool
saves you time and you want help wiring it into your stack, get in touch through his
site.

## License

MIT. See [LICENSE](LICENSE).
