# Execution agents and git isolation

The watcher dispatches the orchestrator, not the execution agents. Your brief tells the
orchestrator how to launch them (Claude Code, Codex, another CLI). This guide explains
the isolation model that makes parallel cards safe.

## One worktree per card

When several cards of the same board and repository run at the same time, they must not
share a git checkout. `card-worktree` gives each card its own working tree on its own
branch, inside the work directory:

```sh
WT=$(~/bin/card-worktree ~/projects/myrepo feat/issue-123-fix-bug KON-123)
# prints e.g. /home/you/kan-agent-workspace/tmp/KON-123/wt-myrepo
```

What the helper guarantees:

- **Idempotent**: calling it again for the same card and branch prints the same path.
- **No branch collision**: a branch already checked out in another worktree is refused
  (`git worktree add` error); two agents can never share a branch.
- **Safe under concurrency**: worktree creation is serialized (`flock` when available,
  portable atomic `mkdir` spin lock on macOS and other POSIX systems).
- **Never switches the shared clone**: the branch is attached to the new worktree, the
  shared clone keeps its own checkout untouched.
- **Branch resolution order**: existing local branch -> `origin/<branch>` -> new branch
  from `origin/main` after a fetch.
- **No surprise target**: everything lives under `$KAW_WORKTREE_ROOT` (default
  `~/kan-agent-workspace/tmp`), as `<root>/<card-name>/wt-<repo>`.

The shared clones in `~/projects/<repo>` stay read-only for agents: `git fetch`, `git
log`, `git show`, `gh` are fine; `git switch`, branch checkouts, edits, commits and
resets are not. The default brief states this explicitly, and the example protocol in
[TEMPLATE.md](TEMPLATE.md) repeats it.

## Launching Claude Code, Codex or another CLI inside the worktree

```sh
# Claude Code
cd "$WT" && claude --model sonnet "Read /path/to/BRIEF.md and implement it."

# Claude Code non-interactive
cd "$WT" && claude -p "Read /path/to/BRIEF.md and implement it."

# Codex
cd "$WT" && codex exec "Read /path/to/BRIEF.md and implement it."

# Herdr supervised session (optional)
hc run --bg --name kon123-fix --cwd "$WT" claude "Read /path/to/BRIEF.md and implement it."
```

Rules for the orchestrator's agent briefs:

- one agent per worktree; never launch a second agent in the same worktree;
- the agent's working directory is the worktree; all commits, pushes and PRs happen
  there;
- when a Codex sandbox refuses to write `.git` (see below), let the orchestrator commit
  from the worktree instead;
- clean up after merge or abandonment:
  `git -C ~/projects/myrepo worktree remove "$WT"`.

## Resuming the same agent on the next round

Prefix the command with `card-agent` and the agent keeps its session from one round to the
next, in the same worktree:

```sh
cd "$WT" && card-agent --card KON-123 --role coder -- claude --model sonnet "Read BRIEF.md and implement it."
cd "$WT" && card-agent --card KON-123 --role coder -- claude --model sonnet "Fix the points in REVIEW.md."
```

Use one role per job (`coder`, `reviewer`) so the review stays independent. Details in
[SESSIONS.md](SESSIONS.md).

## Model routing per task class

A tiny wrapper that maps a task class to a model keeps costs predictable and logs every
launch. Example (`~/bin/agent-run`):

```sh
#!/bin/sh
# agent-run <mecanique|standard|lourd> <claude|codex> "<task>"
set -eu
classe="$1"; agent="$2"; shift 2
case "$agent:$classe" in
  claude:mecanique|claude:standard) flags="--model sonnet" ;;
  claude:lourd)                     flags="--model opus" ;;
  codex:mecanique)                  flags="--profile mecanique" ;;
  codex:standard)                   flags="" ;;
  codex:lourd)                      flags="--profile lourd" ;;
  *) echo "unknown class/agent" >&2; exit 2 ;;
esac
printf '%s\t%s\t%s\t%s\n' "$(date -Is)" "$classe" "$agent" "$(pwd)" >> "$HOME/.local/state/agent-runs.log"
exec "$agent" $flags "$*"
```

Point the brief at it if you use that pattern; otherwise call your CLI directly.

## Sandbox notes

- **Codex** in `workspace-write` mode may refuse writes outside its workspace, which
  includes the main `.git` metadata of a worktree. If you delegate commits to Codex, add
  the parent repo `.git` directory to its writable paths or have the orchestrator commit.
- **Claude Code** in auto/accept mode has normal shell access; commits from the worktree
  work, and it can still be restricted with its own permission flags.
- Never let a git operation happen in the shared clone while another card works there:
  the orchestrator's brief forbids it, and `card-worktree` never touches the shared
  checkout.

## Parallelism settings

To let several cards of the same board and repository run together, set in
`config.toml`:

```toml
[watch]
max_parallel = 3
max_board_parallel = 3
```

Start at `max_board_parallel = 1` and raise it once you have verified that your
orchestrator really uses `card-worktree` (check `git worktree list` in the repo while
cards run). The resource cost per session is small (roughly 150 MB RSS for a Hermes
one-shot in our measurements), but execution agents bring their own RAM cost.

## Multiple repositories per card

A card touching two repositories needs one worktree per repo:

```sh
WT1=$(~/bin/card-worktree ~/projects/myrepo  feat/issue-42-part-a KON-42)
WT2=$(~/bin/card-worktree ~/projects/myrepo2 feat/issue-42-part-b KON-42)
```

Both land under `~/kan-agent-workspace/tmp/KON-42/wt-myrepo` and `wt-myrepo2`.
