# Orchestrators

The watcher launches exactly one process per card: the **orchestrator**. It receives the
brief path in its command line (via `{brief}`) and is responsible for the whole card
routine: understanding the card, claiming it in Kan, dispatching execution agents, and
removing the lock when done.

The default configuration targets [Hermes Agent](https://github.com/NousResearch/hermes-agent),
but the watcher itself is orchestrator-agnostic. This guide covers the contract and how
to wire Hermes, Claude Code, Codex, or a custom script.

## The contract

Whatever the command, the process must:

1. **Read the brief** (path passed in the command line) and follow it.
2. **Apply your Kan protocol**: read the card and all its activities, move it to the
   work column, comment briefly, do or delegate the work, comment the result, move it to
   review.
3. **Launch execution agents** (Claude Code, Codex, ...) in the card's git worktree, not
   in a shared clone.
4. **Remove the lock file** named in the brief's "Lock" section (`rm -f <lock_path>`) at
   the end, success or blocker. This is what allows the next trigger on the card.
5. **Exit.** One-shot or short-lived is expected; a long-lived interactive session would
   hold a parallel slot (`max_parallel`) until it exits or `runtime_max_seconds` expires
   in systemd mode.

The watcher never talks to the orchestrator during its run. Everything it knows comes
from the brief file and the card itself.

## Hermes Agent (default)

Install Hermes Agent yourself (see its repository), install the skill that documents
your Kan protocol (the example config passes `-s kan-board-operations` to preload it),
then:

```toml
[orchestrator]
command = [
  "{home}/.local/bin/hermes", "chat",
  "--query-file", "{brief}",
  "--oneshot",
  "-s", "kan-board-operations",
]
runner = "auto"
unit_prefix = "kan-hermes-"
```

Why `--oneshot`: a scheduled orchestrator must answer the brief and exit; an interactive
TUI would never end. Note that Hermes one-shot sessions are never auto-titled and are
hidden from human session pickers; that is why the default brief starts with:

```
{home}/.local/bin/hermes sessions rename "$HERMES_SESSION_ID" 'KON-123 · subject (dd/mm hh:mm)'
```

If your brief keeps that command, the session is renamed in `state.db` (`title_source=user`)
so you can find it later. Titles are unique in Hermes' store, which is why the watcher
suffixes the title with the trigger time.

### Shipped Hermes skill

The default command preloads `-s kan-board-operations`; the repository ships a generic
version of that skill:
[`templates/hermes/kan-board-operations/SKILL.md`](../templates/hermes/kan-board-operations/SKILL.md).
It documents the Kan REST routes the orchestrator uses, the card routine (read,
claim, comment, worktree delegation, PR, report, move to review), lock removal and the
guard rails.

`install.sh` copies it to `~/.config/kan-agent-watch/skills/kan-board-operations/SKILL.md`
and, when `~/.hermes/skills` exists, installs it to
`~/.hermes/skills/productivity/kan-board-operations/SKILL.md` unless a skill of that name
is already there (your own version is kept). Manual install:

```sh
mkdir -p ~/.hermes/skills/productivity/kan-board-operations
cp templates/hermes/kan-board-operations/SKILL.md \
   ~/.hermes/skills/productivity/kan-board-operations/SKILL.md
```

Adapt column names ("In progress", "In review") and commands to your own board; the
shipped copy is a working default.

## Claude Code as orchestrator

Claude Code has a headless print mode (`claude -p`) that reads a prompt from stdin or the
argument. Pass the brief content or tell it to read the brief path:

```toml
[orchestrator]
command = ["claude", "-p", "Read {brief} and execute it fully. Remove the lock when done."]
runner = "subprocess"
unit_prefix = "kan-claude-"
```

Points to watch:

- Remove or rewrite the Hermes-specific `sessions rename` block in your brief template:
  Claude Code has no `$HERMES_SESSION_ID` or `hermes sessions rename`.
- Give the process the permissions your protocol needs (the brief tells it to change Kan
  cards, run `git`, call `gh`). Keep approval scopes intentional; see [SECURITY.md](SECURITY.md).
- Claude Code sessions are not automatically tracked in a session store by the watcher;
  logs go to `<brief>.log` in subprocess mode.

## Codex as orchestrator

```toml
[orchestrator]
command = ["codex", "exec", "Read {brief} and execute it fully. Remove the lock when done."]
runner = "subprocess"
unit_prefix = "kan-codex-"
```

Same caveats as Claude Code: adapt the brief template (no Hermes session rename), make
sure the sandbox mode allows the Kan and git operations your protocol needs, and expect
the process to exit once the routine is done.

## Any custom script

The cleanest custom orchestrator is a small shell or Python script:

```sh
#!/usr/bin/env bash
# card-dispatch.sh <brief-path>
set -euo pipefail
brief="$1"
title="$(sed -n 's/^- Card: //p' "$brief" | head -1)"
echo "$(date -Is) start $title" >> "$HOME/kan-agent-watch-runs.log"
# call your model / your agents / your protocol here
my-agent-orchestrator --brief "$brief"
echo "$(date -Is) end $title (lock: $(grep -o 'rm -f [^`]*' "$brief" | head -1))" >> "$HOME/kan-agent-watch-runs.log"
```

```toml
[orchestrator]
command = ["{home}/bin/card-dispatch.sh", "{brief}"]
runner = "subprocess"
```

The script must still remove the lock at the end (or delegate that to the brief's
instructions). If your script exits non-zero the watcher does not notice beyond the
status of the subprocess; liveness is pid-based and the lock simply stops being live
when the process ends.

## Choosing `runner`

| Situation | Runner |
| --- | --- |
| Linux with a systemd user session | `systemd` (or `auto`): one transient user unit per session, hard timeout, clean logs in journald. |
| macOS, WSL without user systemd, containers | `subprocess`: detached process, stdout/stderr in `<brief>.log`, pid in the lock. |
| Not sure | `auto`: picks `systemd` only when `systemd-run` and `/run/systemd/system` exist. |

## Writing your protocol into the brief

The watcher only delivers information; the protocol lives in
`~/.config/kan-agent-watch/brief.md.tmpl` (see [TEMPLATE.md](TEMPLATE.md)). The default
template is a working example for Hermes + a Kan workflow with In progress / Review
columns, cards, locks and worktrees. Adapt the wording, column names, languages and
session naming to your own stack.

## Multiple orchestrator profiles

Run one watcher per workspace or board group by giving each instance its own
`--config`, `state_dir` and `unit_prefix`. Two instances on the same workspace with
different configs will double-dispatch: keep a single watcher per workspace.
