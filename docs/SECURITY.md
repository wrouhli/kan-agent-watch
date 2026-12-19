# Security

kan-agent-watch is a small local automation. Its security surface is: one API token,
Kan card content that reaches your orchestrator, and the commands your orchestrator runs.
Keep each part bounded.

## The Kan token

- Stored in `~/.config/kan-agent-watch/kan.env` (created mode 600) or in your environment;
  never in `config.toml`, never in the repository, never printed. `--check` only reports
  presence and length.
- The watcher only performs `GET` requests. A read-capable workspace member key is enough
  for polling; the orchestrator's own Kan credentials decide what it can change.
- The watcher itself does not need Kan write access, even though it might be handed a key
  that has it (kan.bn member keys are usually full member rights). Restricting the key is
  a kan.bn capability matter; if your key can write, treat the watcher host as able to
  write.

## Trust boundary: card content is input

Briefs include card titles and the text of triggering activities (`{{card_title}}`,
`{{triggers}}`). Anyone who can comment on a card in a ready list, or move a card there,
controls part of the text that lands in your orchestrator's prompt. This is the same
trust model as an inbox: the orchestrator reads external input.

Mitigations that stay simple:

- Keep the ready-for-agent permission limited to people you trust to address agents.
- Keep the orchestrator's and execution agents' permissions scoped: the brief tells them
  what to do, but the OS, the CLI's approval settings and git/remote permissions decide
  what they *can* do.
- Avoid giving execution agents unattended credentials beyond what the task needs; review
  your agent CLIs' auto-approval settings before raising `max_parallel`.
- Prefer the orchestrator's own session records and the watcher's `briefs/` directory
  for audit: the brief is exactly what the model received.

## Process permissions

- systemd runner: sessions run as your user in transient units. `runtime_max_seconds`
  (default 2 hours) bounds runaway sessions. You can add hardening (`NoNewPrivileges=`,
  `ProtectSystem=`) by wrapping the command in your own script and launching that, or by
  switching to a dedicated user for the timer.
- subprocess runner: sessions are detached children of the watcher process with the
  configured `PATH`. They inherit your environment; keep secrets out of the watcher's
  environment or run it with a minimal environment.
- `card-worktree` only creates git worktrees under the configured worktree root; it never
  switches or edits the shared clone checkout.

## Approval discipline

The watcher launches orchestrators without asking you; that is its purpose. The safety
comes from the protocol you write in the brief: what an orchestrator may do unattended
(comment, move cards, open branches, open PRs) versus what stays behind your approval
(merging, deploying, spending, publishing). Make that explicit in your template. The
shipped template already treats merges and production changes as human decisions in most
workflows; adapt to yours.

## Reporting a security issue

Open a private report on the repository (GitHub "Report a vulnerability") rather than a
public issue with a working exploit. Keep reports factual: affected version, config
sketch without secrets, reproduction steps.
