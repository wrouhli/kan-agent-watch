"""Offline tests for bin/card-agent, with fake agent stores. No network, no paid calls."""

import contextlib
import importlib.util
import io
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch

HELPER = Path(__file__).resolve().parents[1] / "bin" / "card-agent"


def load_module():
    loader = SourceFileLoader("card_agent_under_test", str(HELPER))
    spec = importlib.util.spec_from_loader("card_agent_under_test", loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules["card_agent_under_test"] = module
    loader.exec_module(module)
    return module


class CardAgentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        self.store = self.t / "state" / "sessions" / "KON-1.json"
        env = patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.t / "claude"),
                                      "CODEX_HOME": str(self.t / "codex"),
                                      "HERMES_HOME": str(self.t / "hermes")})
        env.start()
        self.addCleanup(env.stop)
        idle = patch.object(self.m, "pid_runs", return_value=False)
        self.pid_runs = idle.start()
        self.addCleanup(idle.stop)

    def launch(self, *cmd, role="coder", limit=120_000, new=False, dry=False):
        with contextlib.redirect_stderr(io.StringIO()):
            return self.m.prepare("KON-1", role, list(cmd), self.store, limit, new, dry)

    def claude_transcript(self, session_id):
        path = self.t / "claude" / "projects" / "p" / f"{session_id}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n")

    def test_claude_resumes_then_restarts_on_request_or_model_change(self):
        first = self.launch("claude", "--model", "sonnet", "do it")
        self.assertEqual(first[1], "--session-id")
        self.assertEqual(first[3:5], ["--autocompact", "120000"])
        self.claude_transcript(first[2])
        second = self.launch("claude", "--model", "sonnet", "fix it")
        self.assertEqual(second[1:3], ["--resume", first[2]])
        self.assertEqual(second[-1], "fix it")
        self.assertEqual(self.launch("claude", "--model", "opus", "x")[1], "--session-id")
        self.assertEqual(self.launch("claude", "--model", "sonnet", "x", role="reviewer")[1], "--session-id")
        again = self.launch("claude", "--model", "sonnet", "x", new=True)
        self.assertEqual(again[1], "--session-id")
        self.assertNotEqual(again[2], first[2])

    def test_claude_missing_transcript_or_other_directory_starts_fresh(self):
        first = self.launch("claude", "x")
        self.assertEqual(self.launch("claude", "x")[1], "--session-id")
        second = self.launch("claude", "x")
        self.claude_transcript(second[2])
        other = self.t / "other"
        other.mkdir()
        with patch.object(self.m.os, "getcwd", return_value=str(other)):
            self.assertEqual(self.launch("claude", "x")[1], "--session-id")
        self.assertNotEqual(first[2], second[2])

    def test_claude_compaction_floor_and_opt_out(self):
        self.assertIn("100000", self.launch("claude", "x", limit=50_000))
        self.assertNotIn("--autocompact", self.launch("claude", "x", limit=0))

    def test_codex_finds_main_session_by_marker(self):
        first = self.launch("codex", "-s", "workspace-write", "do it")
        marker = json.loads(self.store.read_text())["coder|codex|"]["marker"]
        self.assertTrue(first[-1].endswith(marker))
        day = self.t / "codex" / "sessions" / "2026"
        day.mkdir(parents=True)
        for name, meta in (("a-guardian", {"id": "sub", "parent_thread_id": "main"}), ("b-main", {"id": "main"})):
            (day / f"{name}.jsonl").write_text(json.dumps({"payload": meta}) + "\n" + json.dumps({"t": marker}) + "\n")
        self.assertEqual(
            self.launch("codex", "-s", "workspace-write", "fix it"),
            ["codex", "-c", "model_auto_compact_token_limit=120000", "-s", "workspace-write", "resume", "main", "fix it"])

    def test_codex_exec_keeps_flags_before_resume(self):
        cmd = self.m.codex_command(["codex", "exec", "--skip-git-repo-check", "t"], {"id": "i"}, True, 0)
        self.assertEqual(cmd, ["codex", "exec", "--skip-git-repo-check", "resume", "i", "t"])

    def hermes_store(self, prompt, size):
        (self.t / "hermes").mkdir()
        con = sqlite3.connect(self.t / "hermes" / "state.db")
        con.execute("create table messages (session_id, role, content, tool_calls, timestamp, active)")
        con.execute("insert into messages values ('h1', 'user', ?, null, ?, 1)", (prompt, time.time()))
        con.execute("insert into messages values ('h1', 'tool', ?, null, ?, 1)", ("x" * size, time.time()))
        con.execute("insert into messages values ('h1', 'tool', ?, null, ?, 0)", ("x" * 10_000_000, time.time()))
        con.commit()
        con.close()

    def test_hermes_resumes_and_compacts_only_when_large(self):
        brief = self.t / "brief.md"
        brief.write_text("# Card KON-1 at 10:00\n")
        cmd = ("hermes", "chat", "--query-file", str(brief), "--oneshot")
        self.assertEqual(self.launch(*cmd), list(cmd))
        self.hermes_store("# Card KON-1 at 10:00", 200_000)
        brief.write_text("# Follow-up\n")
        with patch.object(self.m.subprocess, "run") as run:
            self.assertEqual(self.launch(*cmd), [*cmd, "--resume", "h1"])
            run.assert_not_called()
            self.assertEqual(self.launch(*cmd, limit=60_000), [*cmd, "--resume", "h1"])
            self.assertIn("/compress", run.call_args.args[0])

    def test_open_session_is_refused(self):
        self.launch("claude", "x")
        self.pid_runs.return_value = True
        with self.assertRaises(SystemExit) as ctx:
            self.launch("claude", "y")
        self.assertEqual(ctx.exception.code, self.m.EXIT_BUSY)

    def test_unknown_agent_and_dry_run_change_nothing(self):
        self.assertEqual(self.launch("my-agent", "x"), ["my-agent", "x"])
        self.launch("claude", "x", dry=True)
        self.assertFalse(self.store.exists())


if __name__ == "__main__":
    unittest.main()
