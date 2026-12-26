# Sessions: one per card, resumed on every round

A card rarely ends in one round: you comment, move it back to the ready list, and the agents
work again. Without session reuse, every round starts new conversations that read the card,
the rules and the code again. With it, each role on a card keeps one session:

| Role | Session |
| --- | --- |
| Orchestrator | one, resumed each time the card comes back |
| `coder` | one, resumed for every fix or addition |
| `reviewer` | one, separate from the coder so the review stays independent |

## Turn it on

New installs have it on. For an existing install, run `./install.sh` again, then add:

```toml
[sessions]
reuse = true
fresh_keywords = ["fresh session"]
```

Your existing `brief.md.tmpl` is kept by the installer. Add `{{session_rules}}` to it, as in
[`templates/brief.md.tmpl`](../templates/brief.md.tmpl), otherwise only the orchestrator
resumes its session: its brief would not say how to resume the coder and the reviewer.

## How it works

The watcher launches the orchestrator through `card-agent`, which records sessions in
`<state_dir>/sessions/<card>.json` and adds the right flags:

| Agent | First launch | Next launches | With `max_context_tokens` set |
| --- | --- | --- | --- |
| Claude Code | `--session-id <uuid>` | `--resume <id>` | `--autocompact <tokens>` |
| Codex | a marker in the prompt, used to find the session | `resume <id>` | `-c model_auto_compact_token_limit=<tokens>` |
| Hermes | found by its first prompt in `state.db` | `--resume <id>` | `/compress` before the run |

By default no compaction flag is passed: each agent compacts long sessions by its own rules and
settings. Set `max_context_tokens` only to compact earlier.

Any other command runs unchanged. When a session is resumed, the watcher sends
`followup.md.tmpl` (only the new activities) and keeps the full brief next to it as
`<brief>.full.md`, in case the session has lost its context.

## When a new session starts

- the first launch for a card and role;
- another agent or model (a prompt cache is not shared between models);
- another working directory, for Claude Code and Codex;
- the earlier session was deleted;
- a trigger comment contains one of `fresh_keywords` (orchestrator), or `--new` is passed.

If the session is still open in a terminal, `card-agent` exits with code 75 and starts
nothing: send the follow-up to that terminal.

## Does it save tokens?

Usually, but not always. Resuming avoids exploring the code again. In exchange, every call
carries the earlier history. Cached reads are cheap, not free, so a very long session can cost
more than a new one: set `max_context_tokens` if that happens to you. Two habits help more than any
setting: put all your feedback in one comment, and create a new card for unrelated work.

## Using card-agent alone

```sh
card-agent --card KON-123 --role coder -- claude --model sonnet "Implement BRIEF.md"
card-agent --card KON-123 --role coder --new -- claude --model sonnet "Start over from BRIEF.md"
card-agent --card KON-123 --role coder --dry-run -- claude --model sonnet "x"   # print only
```

For Claude Code and Codex, the task must be the last argument.

## Compatibility

Tested with Claude Code 2.1.358, Codex CLI 0.177.3 and Hermes Agent 1.1.0. Codex and Hermes
session files are read, never written. If a future version stores them differently, the
session is not found and a new one starts.
