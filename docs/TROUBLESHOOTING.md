# Troubleshooting

Start with:

```sh
kan-agent-watch --config ~/.config/kan-agent-watch/config.toml --check
```

`--check` catches missing config values, missing token, missing template, missing
workspace directory and unavailable runner.

## Nothing happens

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| No `event=` line at all in `events.log` | Timer not running, or every tick fails before logging | `systemctl --user status kan-agent-watch.timer`, `journalctl --user -u kan-agent-watch.service -n 50` |
| `event=error` with `curl rc=28` | Network timeout towards Kan | Check connectivity, retry next tick; nothing is lost |
| `event=error` with `http=401` or `403` | Token missing/expired or wrong base URL | Refresh the token in `kan.env` or the environment |
| Tick exits 0 but card keeps sitting there | No trigger newer than the cursor; card is not in a ready list; only the orchestrator or another member acted on it | Check the ready list name prefix, the card's column, and who acted |
| Dry-run marker forgot | A `DRY_RUN` file in the state dir forces observation mode | `rm ~/.local/state/kan-agent-watch/DRY_RUN` |
| `event=wait_lock` forever | Lock exists; session alive (long), or dead but grace window not elapsed | Check `systemctl --user list-units 'kan-hermes-*'` or `kill -0 <pid>`; wait one tick after the grace window |

## A card triggers but no session starts

- Look at `event=spawn_failed ... error=...` in `events.log`.
- With the systemd runner: `systemd-run --user --version` must work and the user bus
  must be reachable (`systemctl --user status`). In containers/WSL use
  `runner = "subprocess"`.
- With the subprocess runner: check that the first element of `[orchestrator].command`
  is an absolute path or on `[orchestrator].path`; check the `<brief>.log` next to the
  brief for immediate errors.
- `command` elements are passed as argv, not through a shell: no pipes, `&&`, or `~`
  inside them. Use absolute paths or `{home}`.

## Wrong workspace or members

- `workspace_slug` is the slug from the Kan URL (`https://kan.example.com/workspace/<slug>`),
  not the workspace display name.
- `trigger_user_emails` must match the email of the Kan account whose activity should
  trigger, exactly as returned by `GET /workspaces/{id}/members`. If no member matches,
  the tick errors with `aucun utilisateur trouvé` / "no user found".
- `orchestrator_email` empty disables entry triggers: cards placed by the orchestrator
  in the ready list will not auto-start.

## Cards do not appear / lists look empty

- The Kan API returns empty `cards` arrays unless `cardView=full` is passed. The watcher
  passes it; if you are debugging with curl, use
  `GET /boards/{id}?cardView=full`.
- Ready list matching uses a lowercase prefix: a list named `2 - Prêt pour agent` does
  not match `prêt pour agent`; add the prefix or rename the list.

## Session titles are missing (Hermes)

Hermes one-shot sessions (`chat --oneshot`) are never auto-titled and are hidden from
human session pickers. The default brief starts with a `hermes sessions rename` command
using `$HERMES_SESSION_ID`; if titles are missing, check that the template still contains
that block and that `hermes` is on the orchestrator `PATH`. Titles are unique in Hermes'
store: the watcher appends the trigger time to avoid collisions between two sessions of
the same card.

## Concurrency surprises

| Symptom | Cause |
| --- | --- |
| Only one card runs at a time on the same board | `max_board_parallel = 1` (default). Raise it if your workflow isolates worktrees. |
| Only one card runs at a time, any board | `max_parallel = 1`, or long sessions holding slots; check running units. |
| A card waits (`wait_board` / `wait_session`) and never retries | It retries on every tick; make sure the timer still runs and the lock/board occupancy actually ends. |
| Two sessions on the same card at once | Lock was removed early by the orchestrator, or `state_dir` differs between two watcher instances. |

## Git conflicts between cards

If two cards of the same repository collide, the orchestrator is not using the card
worktree. Verify while cards run:

```sh
git -C ~/projects/myrepo worktree list
```

Expected: the shared clone stays on its own branch and each running card has a `wt-*`
entry. If not, check that the brief template still contains the "Git isolation" section,
that `[execution].worktree_helper` points to an installed `card-worktree`, and that the
orchestrator passes the printed path as the execution agent's working directory.

## `card-worktree` errors

| Message | Meaning |
| --- | --- |
| `not a git repository` | First argument is not a clone/worktree of a git repo. |
| `cannot resolve the main clone from ...` | `git rev-parse --git-common-dir` returned something unexpected; check the repo is healthy. |
| `existing worktree ... is on 'x', not 'y'` | The target path already exists on another branch; choose another card name or remove the stale worktree. |
| `fatal: '<branch>' is already checked out at ...` (git error) | Another worktree already has that branch; reuse it instead of creating a second one. |
| `origin/main not found` | Clone has no `origin` remote or empty remote; create the branch or add a remote. |

## Python / platform issues

| Symptom | Fix |
| --- | --- |
| `ModuleNotFoundError: tomllib` | Python < 3.11: `pip install tomli`, or install Python 3.11+. |
| `systemctl --user` fails during install | No user systemd session: install with `--no-systemd` and schedule with cron/launchd. |
| Sessions start but never exit | Interactive CLI launched instead of one-shot mode (e.g. plain `claude` without `-p`, or `hermes chat` without `--oneshot`); replace with the non-interactive form. |
| Cron runs but nothing triggers | Cron often lacks `PATH`; `runner = "subprocess"` and `[orchestrator].path` cover the orchestrator, and the watcher only needs `python3` and `curl` from cron's PATH. |

## Still stuck

Run one tick by hand with visible output:

```sh
kan-agent-watch --config ~/.config/kan-agent-watch/config.toml
```

`events.log` and stderr are the ground truth. If a card should trigger and does not,
inspect its activities through the same API the watcher reads:
`GET /cards/{id}/activities?limit=100&order=oldest` and compare with the card entry in
`state.json`.
