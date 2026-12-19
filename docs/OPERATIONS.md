# Operations

Day-to-day running of kan-agent-watch: what to look at, what each file means, and how to
recover from common states.

## Daily monitoring

```sh
# recent meaningful events (no per-tick noise)
tail -50 ~/.local/state/kan-agent-watch/events.log

# is the timer ticking?
systemctl --user list-timers kan-agent-watch.timer
systemctl --user is-active kan-agent-watch.timer

# last tick output and errors
journalctl --user -u kan-agent-watch.service -n 30 --no-pager

# live orchestrator sessions
systemctl --user list-units 'kan-hermes-*.service' --state=running,activating
```

With the subprocess runner, look at the session log written next to its brief:
`~/.local/state/kan-agent-watch/briefs/<ref>-<epoch>.log`.

Healthy signs: `event=trigger` lines when you move or comment cards, no `event=error`,
timers firing every 60 s.

## State directory layout

```
~/.local/state/kan-agent-watch/
├── state.json                 # cursors, actors cache, waiting keys (dry-run: state.dryrun.json)
├── events.log                 # one line per event
├── watch.lock                 # flock file of the tick (always exists, content empty)
├── DRY_RUN                    # optional marker file: forces dry-run mode for the timer
├── locks/
│   ├── <cardPublicId>.json    # live card locks
│   ├── <cardPublicId>.dead-<epoch>.json    # archived after a dead session
│   └── <cardPublicId>.stale-<epoch>.json   # archived legacy/expired lock
└── briefs/
    ├── KON-123-1767261600.md  # brief handed to the orchestrator
    └── KON-123-1767261600.log # subprocess runner output for that brief
```

## Pausing and resuming

- Pause polling: `systemctl --user stop kan-agent-watch.timer`.
- Observation only (timer keeps ticking, nothing launches):
  `touch ~/.local/state/kan-agent-watch/DRY_RUN`; remove the file to go live.
- Manual single tick: `kan-agent-watch --config ...` (the flock makes it safe alongside
  the timer; it exits immediately if a tick is already running).

## Failed or stuck cards

| What you see | Interpretation | Action |
| --- | --- | --- |
| `wait_lock` for a card whose session is gone | Lock still present; dead detection has not run yet or the grace window (`unit_start_grace_seconds`, 45 s default) has not elapsed | Wait one tick; the watcher archives the dead lock (`dead_unit`) and relaunches. |
| Card never fires after you commented | Card is not in a ready list (watcher reads ready lists only), or comment is older than the cursor, or the orchestrator account made the comment (anti-loop) | Move the card back to the ready list. |
| Card fires again right after your comment | You moved it to the ready list AND commented: every trigger-user activity newer than the cursor counts | Expected: one launch, not one per comment. |
| `wait_session` repeatedly | All `max_parallel` slots are taken by long sessions | Check running units, wait, or raise `max_parallel`. |
| `wait_board` repeatedly | Board hit `max_board_parallel` | Wait for its sessions to end, or raise `max_board_parallel` (worktrees required). |
| `spawn_failed` | The orchestrator command could not be launched | Fix config/command; the lock was removed and the cursor was not advanced, so the card triggers again automatically. |
| Old lock files accumulating under `locks/` | Archived `.dead-*` / `.stale-*` files are audit trail, never read | Delete them whenever you like. |

## Resetting state

- **Re-dispatch one card's full history**: stop the timer, delete its entry from
  `state.json` (`"cards": { "<cid>": ... }`) and its lock if any, start the timer. Every
  triggering activity of the card becomes new again.
- **Start from scratch**: stop the timer, move `state.json` aside (keep `locked/` if you
  have live sessions), start the timer. All cards in ready lists with trigger-user
  activity will fire once, up to `max_parallel` per tick.
- Never edit `state.json` while a tick is running; the watcher writes it atomically
  (`state.tmp` then rename), but your manual edit would race with the next tick.

## Backups

State is small and reconstructible: backing up `config.toml`, `brief.md.tmpl` and
(optionally) `state.json` is enough. Locks and briefs are operational artifacts; briefs
are useful to keep for audit if you want to know what instructions a session received.

## Upgrading

`git pull && ./install.sh` refreshes binaries and systemd units, keeps your config, env
file, template and state. Restarting the timer is only needed when `--interval` changed:

```sh
systemctl --user daemon-reload
systemctl --user restart kan-agent-watch.timer
```

## Resource footprint

A tick is a short-lived Python process: measured on a small ARM server (OnePlus 6) with
3 boards and a few ready cards, about 3 to 4 seconds wall time, under 1 second CPU, ~14 MB
peak RSS, 7 HTTP requests and ~60 KB downloaded per tick at a 60-second interval. Scaling
the interval to 1 minute doubles that (still ~1.3% of one core on average). A running
orchestrator session costs its own CLI footprint (~150 MB RSS for a Hermes one-shot);
execution agents bring their own.

Tuning knobs: increase `--interval` (120 s halves CPU/network), widen
`exclude_board_keywords`, and keep ready lists short. The watcher reads activities of all
ready cards each tick; a large ready queue increases request count linearly.

## Log rotation

`events.log` grows by one line per event. It is safe to truncate or rotate at any time
(e.g. `: > ~/.local/state/kan-agent-watch/events.log`); nothing reads it back. Briefs
accumulate one file per launch; prune `briefs/` periodically if you care about disk.

## Health checklist

- `kan-agent-watch --check` returns `OK`.
- Timer active and firing at your interval.
- `events.log` shows triggers for recent card activity.
- No `event=error` in the last few ticks.
- `locks/` has one lock per running unit, no orphan lock older than one tick.
