---
name: Bug report
about: Something in kan-agent-watch does not behave as documented
labels: bug
---

**What happens**

**What you expected**

**Environment**
- kan-agent-watch version (`kan-agent-watch --version`):
- OS and Python version:
- Runner (`systemd` / `subprocess` / `auto`):
- Orchestrator CLI (Hermes, Claude Code, Codex, custom):

**`kan-agent-watch --check` output** (prints no secret)

```
paste here
```

**Relevant `events.log` lines**

```
paste here
```

**Config sketch** (keys and structure only, no token, no private emails)

```toml
[kan]
workspace_slug = "..."
trigger_user_emails = ["...@example.com"]
[orchestrator]
runner = "..."
command = ["...", "{brief}"]
```
