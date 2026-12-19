# Architecture

```
                 ┌──────────────────────────────────────────────┐
                 │                  kan.bn API                  │
                 │  GET /workspaces, /boards?cardView=full,     │
                 │      /cards/{id}/activities (paged)          │
                 └───────────────▲──────────────────────────────┘
                                 │ read-only polling every tick
                 ┌───────────────┴──────────────────────────────┐
                 │             kan-agent-watch                  │
                 │  state.json: per-card cursors                │
                 │  locks/<card>.json: live sessions & boards   │
                 │  briefs/<ref>-<epoch>.md: per-launch brief   │
                 │  events.log: one line per meaningful event   │
                 └───────────────┬──────────────────────────────┘
                                 │ brief path + lock + launch
                                 ▼
                 ┌──────────────────────────────────────────────┐
                 │   orchestrator (Hermes Agent, Claude Code,   │
                 │   Codex, custom CLI) · one session per card  │
                 └───────┬───────────────────────┬──────────────┘
                         │ reads the brief       │ Kan writes (its own account)
                         │                       ▼
                         │             moves cards, comments, attaches files
                         │
                         ▼
        ┌───────────────────────────────────────────────┐
        │ execution agents (Claude Code, Codex, ...)    │
        │ one git worktree per card, never shared clone │
        └───────────────────────────────────────────────┘
```

The watcher is the only component that polls. It never writes to Kan, never runs
execution agents, and never calls a model. The orchestrator owns the Kan protocol; the
execution agents own the code changes.

## Why polling

Kan webhooks exist but cover only `card.created`, `card.updated` (title, description,
due date), `card.moved` and archive events. There is **no comment or @mention event** and
no global activity feed. An "agent, pick this up" comment cannot be delivered by webhook,
so any automation that reacts to comments must poll `GET /cards/{id}/activities` per
candidate card. The watcher only polls cards sitting in a ready list, which keeps the
cost proportional to the queue, not the whole workspace.

### Why curl

HTTP calls shell out to `curl` on purpose: on Cloudflare-fronted Kan hosts some Python
HTTP clients got 403 responses or hung on POSTs, while `curl` stayed reliable and its
exit code plus trailing `http_code` make failures explicit.

## A tick, step by step

1. **Lock.** Open `<state_dir>/watch.lock` with a non-blocking `flock`. If another tick
   holds it, exit 0 silently.
2. **Credentials.** Read the Kan base URL and token (environment first, then env file).
3. **Workspace and actors.** Resolve the workspace from its slug and cache members for
   `actors_max_age_days`. Derive trigger user ids and the orchestrator id from emails.
4. **Boards.** List the workspace boards, skip excluded names, keep boards that own a
   list whose name starts with a ready prefix.
5. **Cards.** For each card of each ready list:
   - read the full activities (all pages, oldest first);
   - select trigger activities: any activity by a trigger user, or by the orchestrator
     when it creates a card in the ready list or moves a card into it; ignore everything
     else (orchestrator comments/updates, other members);
   - keep those newer than the card's stored cursor (`cursor_at`);
   - apply the quiet window to orchestrator-placed entries;
   - skip the card if its lock is still live, logging `wait_lock` once per new trigger.
   - if the existing lock is dead (unit gone or pid gone), move it aside as
     `.dead-<epoch>.json` and keep a note for the next launch.
6. **Capacity.** Count live orchestrator sessions and per-board usage from the locks
   (see below), compute `slots = max_parallel - active`.
7. **Dispatch.** Walk candidates in API order (cards order inside the list, then board
   order):
   - no free slot -> `wait_session` once, keep the cursor untouched;
   - board at `max_board_parallel` -> `wait_board` once, keep the cursor untouched;
   - otherwise render the brief, write the lock, launch the orchestrator, advance the
     card cursor to the newest activity, log `trigger`, decrement the slot, increment the
     board counter.
8. **Save state** (`state.json` or `state.dryrun.json` in dry-run mode).

Because cursors only advance on a successful launch, a card that waits loses nothing: at
the first tick where a slot and board capacity exist, the same pending triggers launch it.

## Trigger rules

| Actor | Event | Triggers? |
| --- | --- | --- |
| Trigger user (`trigger_user_emails`) | Any activity on a ready card (comment, move, title, description, label, attachment...) | Yes, immediately (no quiet window) |
| Orchestrator (`orchestrator_email`) | `card.created` (created directly in a ready list) | Yes, after `quiet_seconds` |
| Orchestrator | `card.updated.list` moving into the ready list | Yes, after `quiet_seconds` |
| Orchestrator | Comment, label, member, title, other moves | No (anti-loop) |
| Other workspace members | Anything | No |
| Anyone | Activity while the card is not in a ready list | Not seen (the watcher only reads ready lists) |

Consequence: moving a card out of the ready list removes it from the watcher instantly.
A card parked in "In progress" with a question for you will not fire when you answer in
a comment; move it back to the ready list to dispatch it again.

## State model

`state.json`:

```json
{
  "version": 1,
  "workspace_id": "ws_public_id",
  "actors": {"user_uuid": {"name": "...", "email": "..."}},
  "actors_fetched_at": "2026-01-01T10:00:00+00:00",
  "cards": {
    "<cardPublicId>": {
      "cursor_at": "2026-01-01T09:59:00.000Z",
      "cursor_id": "<activityPublicId>",
      "cursor_at_local": "2026-01-01T10:00:00+00:00",
      "title": "Card title",
      "board": "Board name",
      "last_triggered_at": "2026-01-01T10:00:00+00:00",
      "session": "kan-hermes-123-1767261600"
    }
  },
  "waiting": {
    "board:<cid>": "<boardPublicId>",
    "slots:<cid>": "full",
    "<cid>": "<triggerActivityPublicId>"
  }
}
```

- `cards[cid].cursor_at` is the activity timestamp watermark used to filter future
  triggers. Deleting an entry (or the whole state file) makes the card's entire history
  look new: the next tick would consider all triggering activities of that card.
- `waiting` only deduplicates wait log lines; it never blocks a launch by itself.

## Locks and recovery

`locks/<cardPublicId>.json` is written before the orchestrator starts and is expected to
be removed by the orchestrator at the end of its routine (`rm -f <lock>` is in the brief).

```json
{
  "card": "<cardPublicId>",
  "cardNumber": 123,
  "board": "<boardPublicId>",
  "board_name": "Project board",
  "triggered_at": "2026-01-01T10:00:00+00:00",
  "new_triggers": 2,
  "brief": "/.../briefs/KON-123-1767261600.md",
  "runner": "systemd",
  "unit": "kan-hermes-123-1767261600"
}
```

In subprocess mode the `unit` field is replaced by `pid` after launch.

Liveness rules (`lock_is_active`):

| Lock content | Live when | Dead when |
| --- | --- | --- |
| `unit` (systemd runner) | `systemctl --user is-active <unit>` is active/activating/reloading | not active and older than `unit_start_grace_seconds` |
| `pid` (subprocess runner) | `kill(pid, 0)` succeeds | pid gone and older than `unit_start_grace_seconds` |
| neither (legacy) | `triggered_at` younger than `lock_stale_minutes` | older |

When a dead lock is found for a card that has new triggers, the watcher renames it to
`<cid>.dead-<epoch>.json` (or `.stale-<epoch>.json` for expired legacy locks), logs
`dead_unit` / `stale_lock`, and appends a watcher note to the next brief telling the
orchestrator to verify the real card state before relaunching. Archived locks are never
read again; keep or delete them freely.

## Concurrency model

- `max_parallel` (default 3) caps all live orchestrator sessions together.
- `max_board_parallel` (default 1) caps sessions per Kan board. To allow several cards
  of the same board and repository to run together, raise it and keep the worktree
  isolation the brief already mandates (see [EXECUTORS.md](EXECUTORS.md)).
- Capacity is computed once per tick: live locks/units plus sessions launched earlier in
  the same tick. Sessions that finish during the tick free their slot at the next tick.
- One card never runs twice: its lock is live until the orchestrator removes it. If an
  orchestrator forgets to remove the lock, the card waits until the session is detected
  dead (`unit_start_grace_seconds` after the unit/pid disappears).

## Event log

`events.log` gets one line per interesting event, never per empty tick:

| Event | Meaning |
| --- | --- |
| `trigger` | Session launched for a card (`card=`, `cid=`, `board=`, `new_triggers=`, `session=`, `brief=`). |
| `dry_run_would_trigger` | Dry-run mode: a card would have been launched (cursor is advanced in `state.dryrun.json` only). |
| `wait_lock` | Card has pending triggers but its lock is live. |
| `wait_board` | Card waits because its board is at `max_board_parallel`. |
| `wait_session` | Card waits because all `max_parallel` slots are taken. |
| `dead_unit` | A lock whose unit is gone was archived; next launch gets a watcher note. |
| `stale_lock` | A legacy/expired lock was archived. |
| `spawn_failed` | Launch command failed; lock removed, cursor not advanced. |
| `error` | Tick-level failure (API timeout, config error...). |

## Failure modes

- **API unreachable mid-tick**: the tick logs `event=error` and exits 1; cursors and
  locks are unchanged, so nothing is lost and the next tick retries.
- **Orchestrator crashes before removing its lock**: detected by unit/pid death on a
  later tick; lock archived, note attached, card dispatched again if triggers remain.
- **Orchestrator removes the lock early**: a second session could start on the same card
  if new triggers exist; the brief forbids removing the lock before the routine ends.
- **Watcher killed mid-tick after writing a lock but before spawning**: the lock has no
  live unit/pid, so it is released by the dead-lock path on the next tick.
- **Dry-run marker left in the state dir**: the systemd timer stays in observation mode
  until you delete the file.
