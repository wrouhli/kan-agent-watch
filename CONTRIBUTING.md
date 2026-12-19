# Contributing

Thanks for considering a contribution. kan-agent-watch is intentionally small and
dependency-free (Python stdlib + curl, POSIX shell); keep it that way unless there is a
strong reason.

## Development setup

```sh
git clone <repo-url> kan-agent-watch
cd kan-agent-watch
python3 -m unittest discover -s tests -v
```

Python 3.11+ is required (`tomllib`). No virtualenv, no third-party package.

## What to work on

- Bug fixes and docs fixes are always welcome.
- Adapters for other trackers than kan.bn are out of scope for the core script; a fork or
  a separate project is the right place.
- New configuration keys must be documented in `config/config.toml.example` **and**
  `docs/CONFIGURATION.md`.
- New template placeholders must be documented in `docs/TEMPLATE.md`.

## Rules for changes

- **One behaviour, one test.** Add or adjust tests under `tests/` for every behaviour
  change; the suite must stay offline (no network, no real Kan, no paid calls).
- **Do not break existing configs.** New keys need defaults; removing or renaming a key
  is a breaking change and needs a major version note in `CHANGELOG.md`.
- **No personal identifiers in code or configs.** Emails, workspace slugs, paths and
  tokens use placeholders (`example.com`, `~`, `my-workspace`).
- **Keep the watcher read-only towards Kan.** PRs that add Kan write calls will not be
  merged; Kan mutations belong to the orchestrator.
- **Events stay stable.** `events.log` event names are part of the operational contract;
  add new ones rather than renaming.
- **Docs travel with the code.** A feature is not done without its guide section.

## Pull requests

1. Branch from `main`: `git switch -c feat/short-topic origin/main`.
2. Small, focused commits; English identifiers and code, French or English docs.
3. Run `python3 -m unittest discover -s tests -v` and `bash -n install.sh bin/card-worktree`
   before opening the PR.
4. Describe what changed and why, and how you tested it (real Kan? sandbox install?
   `--dry-run` observations).

## Reporting issues

Include the output of `kan-agent-watch --check` (it prints no secrets), the relevant
lines of `events.log`, your OS/Python versions and whether you use the systemd or
subprocess runner.

## Security

Do not open public issues containing tokens or working exploits; see
[docs/SECURITY.md](docs/SECURITY.md).

---

_kan-agent-watch is maintained by [Wahid Rouhli](https://www.wahidrouhli.com)._
