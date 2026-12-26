# Brief template

The brief is the only input your orchestrator gets from the watcher. It is rendered from
`brief_template` (default `~/.config/kan-agent-watch/brief.md.tmpl`) on every launch, so
you can change the protocol without touching the watcher.

Two documents split the instructions:

- **the brief** (`brief.md.tmpl`, shipped, rendered per launch): what changed on this
  card, the trigger list, the lock path and the mandatory isolation rules;
- **the skill** (`skills/kan-board-operations/SKILL.md`, shipped, preloaded
  with `-s kan-board-operations` in the default Hermes command): the durable protocol
  for operating on the Kan board (REST routes, claim, comments, PR, report, review,
  lock release). See [ORCHESTRATORS.md](ORCHESTRATORS.md#shipped-hermes-skill).

The shipped template is in English and written for Hermes + a Kan workflow with an
"In progress" step, a worktree rule and a lock file. A French variant is provided in
[`examples/brief.fr.md.tmpl`](../examples/brief.fr.md.tmpl). Copy, adapt, or write your
own.

## Syntax

Placeholders use double braces: `{{card_ref}}`. Unknown placeholders are left untouched
(so `{{typo}}` stays visible in the brief and is easy to spot). Single braces, markdown
code fences and shell variables (`$HERMES_SESSION_ID`, `${WT}`) are never interpreted.
Paths and shell-quoted values are substituted already expanded, so commands in the
template can be copied by the orchestrator as-is.

## Placeholders

| Placeholder | Value |
| --- | --- |
| `{{version}}` | watcher version |
| `{{home}}` | absolute home directory |
| `{{card_ref}}` | human reference: `card_ref_prefix` + card number (`KON-123`), or the public id when no number |
| `{{card_number}}` | card number in the workspace (empty when absent) |
| `{{card_title}}` | card title |
| `{{card_public_id}}` | 12-char card publicId |
| `{{board_name}}` | board name |
| `{{board_public_id}}` | board publicId |
| `{{ready_list_name}}` | ready list name |
| `{{ready_list_public_id}}` | ready list publicId |
| `{{workspace}}` | orchestrator working directory (`[watch].workspace`) |
| `{{state_dir}}` | watcher state directory |
| `{{lock_path}}` | absolute path of this card's lock file |
| `{{session_rules}}` | how to launch execution agents so they resume their session (see [SESSIONS.md](SESSIONS.md)) |
| `{{full_brief}}` | path of the full brief, in the follow-up template only |
| `{{worktree_helper}}` | absolute path of `card-worktree` |
| `{{worktree_root}}` | root directory for card worktrees |
| `{{orchestrator_name}}` | `unit_prefix` without trailing dash (e.g. `kan-hermes`) |
| `{{triggered_at}}` | local ISO timestamp of the launch |
| `{{trigger_count}}` | number of pending trigger activities |
| `{{triggers}}` | markdown bullet list of the trigger activities |
| `{{session_title}}` | unique session title (`KON-123 · subject (dd/mm hh:mm)`, max 100 chars) |
| `{{session_title_shell}}` | same title, shell-escaped for direct copy in a command |

## What a good brief contains

1. **Context**: card reference, board, ready list, timestamp, and the list of trigger
   activities (`{{triggers}}`) so the orchestrator knows what changed without guessing.
2. **What to do first**: session naming (if your orchestrator supports it), reading the
   full card and all activity pages, claiming the card.
3. **The protocol itself**: column names, comment etiquette, when to yield, what not to
   touch (other cards), what to do when blocked.
4. **Isolation rules**: worktree per card, never the shared clone, how to launch
   executors.
5. **The lock**: exact command to remove `{{lock_path}}` at the end, success or blocker.

The shipped template is a concrete example of all five.

## Adapting to another orchestrator

The Hermes-specific block is only:

```
First action, so the session is named in the history (copy the command as-is):

    {{home}}/.local/bin/hermes sessions rename "$HERMES_SESSION_ID" {{session_title_shell}}
```

For Claude Code, Codex or a custom script, delete that block (or replace it with your
own logging convention). Everything else is orchestrator-neutral.

## Changing the language

The brief is read by the model, not by end users: any language works. `examples/` ships
a French template (`brief.fr.md.tmpl`) that mirrors the English one. Keep the commands
and placeholders identical when you translate.

## Testing a template locally

```sh
kan-agent-watch --config ~/.config/kan-agent-watch/config.toml --dry-run
```

Dry-run renders nothing to disk but validates the template path in `--check`
(`ERROR: brief template missing ...`). To render a sample by hand, run a tick with the
`DRY_RUN` marker and inspect `~/.local/state/kan-agent-watch/briefs/` from a real run, or
call the Python API in a REPL:

```python
import importlib.util, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
loader = SourceFileLoader("kaw", "/path/to/kan-agent-watch")
spec = importlib.util.spec_from_loader("kaw", loader)
m = importlib.util.module_from_spec(spec); sys.modules["kaw"] = m; loader.exec_module(m)
cfg = m.load_config(Path("~/.config/kan-agent-watch/config.toml").expanduser())
print(m.build_brief(cfg,
    {"cardNumber": 123, "publicId": "abc123def456", "title": "Example card"},
    {"name": "Board", "publicId": "b1", "readyListName": "Ready for agent", "readyListPublicId": "r1"},
    [{"type": "card.updated.comment.added", "createdAt": "2026-01-01T10:00:00Z",
      "user": {"id": "u1"}, "comment": "go"}],
    Path("/tmp/lock.json")))
```
