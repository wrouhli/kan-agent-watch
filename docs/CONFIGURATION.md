# Configuration reference

Config lives in `~/.config/kan-agent-watch/config.toml` (override with `--config PATH` or
`KAW_CONFIG`). Values are TOML. Paths accept `~` and `{home}`; command arguments accept
`{brief}` (generated brief path) and `{home}`. Run `kan-agent-watch --check` after any
change.

A full commented example is [`config/config.toml.example`](../config/config.toml.example).

Top level:

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `timezone` | string | local system timezone | IANA zone used for timestamps in logs and briefs (`Europe/Paris`, `Africa/Casablanca`...). |

## `[kan]`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `base_url` | string | empty | Kan base URL, e.g. `https://kan.example.com`. Works for hosted [kan.bn](https://kan.bn) and self-hosted [kanbn/kan](https://github.com/kanbn/kan) (REST API `/api/v1`). When empty, `KAN_BASE_URL` from the env file or environment is used. |
| `token_env` | string | `KAN_API_TOKEN` | Name of the variable holding the API token. Read from the process environment first, then from `env_file`. |
| `env_file` | path | `~/.config/kan-agent-watch/kan.env` | `KEY=VALUE` file (mode 600) read for `token_env` and `KAN_BASE_URL`. Missing file is tolerated if the environment provides the values. |
| `workspace_slug` | string | required | kan.bn workspace slug (`GET /workspaces` matches `slug`). |
| `ready_list_prefixes` | list of strings | `["prêt pour agent", "ready for agent"]` | Case-insensitive prefixes of the lists that trigger work. `Prêt pour agent`, `Ready for agent`, `Agent ready`... |
| `exclude_board_keywords` | list of strings | `[]` | Boards whose lowercased name contains one of these substrings are skipped entirely (invoice boards, dashboard boards). |
| `trigger_user_emails` | list of strings | required | Emails of the accounts whose activity on a ready card triggers work (you). Lowercased. |
| `orchestrator_email` | string | empty | Email of the orchestrator's own Kan account. Its creation of a card in a ready list, or move into that list, triggers; its comments and other updates never do. Empty disables entry triggers. |
| `card_ref_prefix` | string | `""` | Prefix for human card references in logs, titles and briefs: `KON-` gives `KON-123`. |

Matching notes:

- Actors are resolved from `GET /workspaces/{id}/members`; workspace members are cached in
  state for `actors_max_age_days` and refreshed automatically.
- Any activity type from a trigger user counts (comment, move, title, description, label,
  attachment...). The orchestrator only counts on `card.created` and `card.updated.list`
  targeting the ready list. Other members never trigger anything.

## `[watch]`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `state_dir` | path | `~/.local/state/kan-agent-watch` | State JSON, locks, briefs, event log, flock file. |
| `workspace` | path | `~/kan-agent-workspace` | Working directory of launched orchestrator sessions. Must exist at runtime. |
| `quiet_seconds` | int | `45` | A card placed in a ready list by the orchestrator only triggers after this many seconds without new activity. Absorbs its setup writes. Ignored for trigger-user activities. |
| `lock_stale_minutes` | int | `120` | Expiry for locks that carry neither a unit nor a pid (old format or manual locks). |
| `unit_start_grace_seconds` | int | `45` | Grace window before a lock whose unit/pid is already dead is declared dead. |
| `actors_max_age_days` | int | `7` | Workspace member cache lifetime. |
| `max_parallel` | int | `3` | Orchestrator sessions allowed at once, all boards included. `0` or negative blocks everything. |
| `max_board_parallel` | int | `1` | Orchestrator sessions allowed at once per Kan board. Set to `max_parallel` to allow parallel cards of the same board/repository (pair it with worktree isolation, see [EXECUTORS.md](EXECUTORS.md)). |
| `page_limit` | int | `100` | Activities page size when reading `GET /cards/{id}/activities`. |
| `max_pages` | int | `20` | Page cap per card (long-lived cards can exceed 100 activities). |

`max_parallel` and `max_board_parallel` are read at every tick. They are the only
knobs needed to go from cautious serial dispatch to parallel dispatch, or back.

## `[orchestrator]`

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `command` | list of strings | required | Command line launched per card. `{brief}` is replaced by the generated brief path, `{home}` by the home directory. Each element is one argument (no shell expansion): `["{home}/.local/bin/hermes", "chat", "--query-file", "{brief}", "--oneshot"]`. |
| `path` | string | `~/.local/bin:~/bin:/usr/local/bin:/usr/bin:/bin` | `PATH` exported to the orchestrator process. `{home}` supported. |
| `runner` | `auto` \| `systemd` \| `subprocess` | `auto` | `systemd`: one transient user unit per session; liveness from `systemctl --user list-units`. `subprocess`: detached process, liveness from pid in the lock. `auto`: `systemd` when `systemd-run` and `/run/systemd/system` exist, else `subprocess`. |
| `unit_prefix` | string | `kan-orchestrator-` | systemd unit prefix (also exposed to the template as `{{orchestrator_name}}`). Units are named `<prefix><cardNumber|cardId>-<epoch>`. |
| `runtime_max_seconds` | int | `7200` | systemd runner only: hard cap per session (`RuntimeMaxSec`). A capped session dies and its lock is released with a watcher note. |
| `spawn_timeout_seconds` | int | `30` | Timeout of the `systemd-run` call itself. |
| `brief_template` | path | `~/.config/kan-agent-watch/brief.md.tmpl` | Instructions file rendered for every launch. Missing template is an error (`--check` catches it). |

## `[execution]`

Only used to feed placeholders into the brief template; the watcher never launches
execution agents itself.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `worktree_helper` | path | `~/.local/bin/card-worktree` | Command shown to the orchestrator for creating a card worktree. |
| `worktree_root` | path | `~/kan-agent-workspace/tmp` | Root directory where `card-worktree` puts worktrees (also set `KAW_WORKTREE_ROOT` when calling the helper directly if you change it). |

## `[sessions]`

See [SESSIONS.md](SESSIONS.md) for how it works.

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| `reuse` | bool | `false` | Resume the card's sessions on every round. Off when the section is missing, so an existing config keeps its behaviour; the example config turns it on. |
| `max_context_tokens` | int | `0` | `0`: each agent compacts by its own rules. Above `0`: compact sessions over this size. Claude Code accepts 100000 at least. |
| `fresh_keywords` | list of strings | `["fresh session"]` | A trigger comment containing one of these starts a new orchestrator session. |
| `helper` | path | `~/.local/bin/card-agent` | The launcher that remembers and resumes sessions. |
| `followup_template` | path | `~/.config/kan-agent-watch/followup.md.tmpl` | Short brief for resumed sessions. When missing, the full brief is used. |

## Environment variables

| Variable | Used by | Effect |
| --- | --- | --- |
| `KAW_CONFIG` | watcher | Default config path when `--config` is not passed. |
| `KAN_API_TOKEN` (or `token_env` value) | watcher | Kan token; overrides the env file. |
| `KAN_BASE_URL` | watcher | Kan base URL when `[kan].base_url` is empty. |
| `KAW_WORKTREE_ROOT` | `card-worktree` | Overrides `~/kan-agent-workspace/tmp` when the helper is called standalone. |

## Minimal example

```toml
[kan]
base_url = "https://kan.example.com"
workspace_slug = "my-workspace"
trigger_user_emails = ["me@example.com"]
orchestrator_email = "hermes@example.com"
card_ref_prefix = "KON-"

[orchestrator]
command = ["{home}/.local/bin/hermes", "chat", "--query-file", "{brief}", "--oneshot"]
```

Every other key takes its default. A complete Hermes configuration is in
[`examples/config.hermes.toml`](../examples/config.hermes.toml).
