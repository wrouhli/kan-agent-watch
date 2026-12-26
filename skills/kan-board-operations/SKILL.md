---
name: kan-board-operations
description: "Kan card protocol for kan-agent-watch orchestrators."
version: 1.1.0
author: Wahid Rouhli
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [Kan, Kanban, Orchestrator, Worktree]
---

# Kan board protocol (kan-agent-watch orchestrator)

You are the orchestrator launched by kan-agent-watch for one card. The brief you were
given names the card, the board, the ready list, the pending trigger activities, the
lock file to remove, and the isolation rules. This skill describes how to operate on the
Kan board while doing that routine.

Column names below are the defaults used by the shipped brief ("In progress",
"In review"). Replace them with the real list names of your board in your own copy of
this skill.

## Credentials and API access

The watcher reads with its own token; your Kan account needs read and write access for
the protocol below. Two ways to reach Kan:

- **REST API via curl** (works everywhere). Store your key in a mode-600 env file:

  ```sh
  # ~/.config/kan/hermes.env  (mode 600, never printed, never committed)
  KAN_BASE_URL=https://kan.example.com
  KAN_API_TOKEN=...
  ```

  ```sh
  set -a; . ~/.config/kan/hermes.env; set +a
  B="$KAN_BASE_URL/api/v1"; H="Authorization: Bearer $KAN_API_TOKEN"
  ```

- **Kan MCP server** if your Hermes config exposes it (`mcp__kan__*` tools). The same
  routes apply; when an MCP tool errors and REST works, prefer REST.

Never print, log or paste the token. Never commit the env file.

## API reference (Kan REST API, `/api/v1`)

Resolve ids from live responses, never from memory: public ids are random 12-char
strings. Use `curl -sS --max-time 25 -H "$H"` and read the HTTP status, do not infer
success.

```
GET    /workspaces                                 # {"results":[...]} ; match your workspace slug
GET    /workspaces/{id}/boards                     # boards + lists (no cards)
GET    /boards/{id}?cardView=full                  # lists WITH cards (without cardView=full cards is empty)
GET    /cards/{id}                                 # card fields: title, description, labels, members, attachments
GET    /cards/{id}/activities?limit=100&order=oldest   # {"results":[...]} paginated by nextCursor
PATCH  /cards/{id}                                 # { "listPublicId": "...", "index": 0 } or title/description
POST   /cards/{id}/comments                        # { "comment": "text" }
POST   /cards/{id}/attachments                     # binary body, headers x-original-filename, x-file-content-type
PUT|DELETE /cards/{id}/members/{workspaceMemberPublicId}
PUT|DELETE /cards/{id}/labels/{labelPublicId}
POST   /cards/{id}/archive                         # archive a finished card (never delete)
```

Facts worth remembering:

- `GET /cards/{id}` returns neither comments nor activities: use
  `GET /cards/{id}/activities`, whose key is `results` and whose comment text sits at
  `activity.comment.comment`. The activity log is also the only way to read back a
  comment you just posted.
- Activities are paginated and long-lived cards span many pages; loop on `nextCursor`
  and concatenate oldest first before concluding anything.
- Activity actors are `activity.user.id` (a UUID), not the 12-char workspace member
  publicId. Resolve the mapping with `GET /workspaces/{id}/members`.
- Card number (`cardNumber`) is the workspace-wide human reference (KON-123 with the
  configured prefix); find a card by scanning boards with `?cardView=full`, because the
  card payload can come back with `listPublicId: null`.
- `PATCH /cards/{id}` moving a card wants a real `listPublicId` read from the board
  payload. Retyping an id from a printed table is the classic self-inflicted 400.
- Upload files as real card attachments when the reader is remote: a local path in the
  card is useless to them. Verify the attachment appears on `GET /cards/{id}`.
- Never delete a card. Finished, merged or superseded cards are archived with
  `POST /cards/{id}/archive`; confirm with `archivedAt` on `GET /cards/{id}`.

## Routine for a watcher brief

1. **Take stock.** Read the brief and its lock path. If the brief starts with a session
   naming command, run it first. Then read the card and every activity page. If another
   session is clearly already working on this card (a launch comment newer than the
   trigger, an active orchestrator unit for this card), comment what you see and yield.
2. **Claim before long work.** Move the card to "In progress" and post a short comment
   saying what you are launching and who does it. A prepared issue and branch are not a
   claim: that is the normal state of a ready card.
3. **Do or delegate the work.**
   - Repository work: create or reuse the card's isolated worktree with the helper
     named in the brief (`card-worktree <repo> <branch> <card_ref>`), which prints the
     worktree path. Never edit, commit, switch branch or reset in a shared clone. Launch
     execution agents (Claude Code, Codex, another CLI) with the worktree as their
     working directory, one agent per worktree. Put their briefs and reports under the
     card's temporary directory (`~/kan-agent-workspace/tmp/<card_ref>/`).
   - Follow the "Agent sessions" section of the brief: launch the coder and the reviewer
     through `card-agent` with a stable role, so each one resumes its own session on later
     rounds. On a follow-up brief, send them only what is new.
   - Verification, research or comments only: do the work directly, no worktree needed.
   - Follow the isolation section of the brief; it is mandatory when several cards run
     at once.
4. **Close the loop.**
   - Work done: commit and push on the card branch, open the pull request with
     `Closes #<issue>` when an issue exists, upload the report as a card attachment
     (`RAPPORT.md`), post one short comment with what changed, what was verified (link
     the PR and preview if any) and what remains, move the card to "In review", then
     read back the card and its activities to confirm comment, attachment and move.
   - Blocked: post a comment stating the exact cause and what you need (authorization,
     missing access, unclear spec), leave the card in "In progress" if the block is
     real, and tell the requester what unblocks it.
   - Card waiting on a human decision: move it to "In review" (or your "For <owner>"
     list), not "Blocked"; ask the question in a comment.
5. **Release the lock.** As the very last step, success or blocker:
   `rm -f <lock_path>` (path given in the brief's Lock section). The watcher only
   relaunches the card once the lock is gone.

Finish with one concise message: what changed, what is verified, what remains.

## Rules

- One writer per card: only the card named in the brief. Do not create, archive, delete
  or move other cards.
- Never move the card backwards; never move it out of the ready list before you have
  actually started.
- Use the column names and labels of your own board; if a move fails, reread the board
  payload instead of guessing.
- Report facts, inference and blockers separately. A verification chain ending in
  `; echo ok` proves nothing: check status codes and reread the target.
- After every write to Kan (comment, move, attachment), read the card or its activities
  back before claiming success.
- Keep the token out of comments, logs and commits.
