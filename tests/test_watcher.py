"""Offline tests for bin/kan-agent-watch. No network, no systemd, no paid calls.

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import dataclasses
import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WATCHER = ROOT / "bin" / "kan-agent-watch"
TEMPLATE = ROOT / "templates" / "brief.md.tmpl"

CONFIG_TEXT = """\
timezone = "UTC"

[kan]
base_url = "http://kan.test"
token_env = "KAW_TEST_TOKEN"
env_file = "@ENV@"
workspace_slug = "ws"
ready_list_prefixes = ["prêt pour agent", "ready for agent"]
exclude_board_keywords = ["invoice"]
trigger_user_emails = ["me@test"]
orchestrator_email = "hermes@test"
card_ref_prefix = "KON-"

[watch]
state_dir = "@STATE@"
workspace = "@STATE@"
quiet_seconds = 45
lock_stale_minutes = 120
unit_start_grace_seconds = 45
actors_max_age_days = 7
max_parallel = 3
max_board_parallel = 1
page_limit = 100
max_pages = 20

[orchestrator]
command = ["/bin/true", "{brief}"]
path = "/usr/bin:/bin"
runner = "@RUNNER@"
unit_prefix = "kan-test-"
runtime_max_seconds = 7200
spawn_timeout_seconds = 30
brief_template = "@TEMPLATE@"

[execution]
worktree_helper = "/usr/local/bin/card-worktree"
worktree_root = "@STATE@"
"""


def load_module():
    import sys
    loader = SourceFileLoader("kaw_under_test", str(WATCHER))
    spec = importlib.util.spec_from_loader("kaw_under_test", loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules["kaw_under_test"] = module
    loader.exec_module(module)
    return module


class WatcherTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name)
        self.state_dir = t / "state"
        self.env_file = t / "kan.env"
        self.env_file.write_text("", encoding="utf-8")
        self.config_path = self.write_config()

    def write_config(self, runner="systemd", **replacements):
        text = CONFIG_TEXT.replace("@STATE@", str(self.state_dir)).replace("@ENV@", str(self.env_file))
        text = text.replace("@TEMPLATE@", str(TEMPLATE)).replace("@RUNNER@", runner)
        for old, new in replacements.items():
            text = text.replace(old, new)
        path = Path(self.tmp.name) / f"config-{runner}.toml"
        path.write_text(text, encoding="utf-8")
        return path

    def cfg(self, **kwargs):
        base = self.m.load_config(self.config_path)
        return dataclasses.replace(base, **kwargs) if kwargs else base


class TriggerRulesTest(WatcherTestBase):
    TRIGGERS = {"u-human"}
    ORCH = "h-hermes"
    READY = "list-ready"
    OTHER = "list-encours"

    def act(self, uid, typ, to_list=None, created="2026-12-18T19:25:43.756Z"):
        return {"user": {"id": uid}, "type": typ, "createdAt": created, "toList": to_list}

    def test_trigger_activities(self):
        cases = [
            ("trigger user comment", self.act("u-human", "card.updated.comment.added"), True),
            ("trigger user label", self.act("u-human", "card.updated.label.added"), True),
            ("orchestrator card.created", self.act(self.ORCH, "card.created"), True),
            ("orchestrator move to ready", self.act(self.ORCH, "card.updated.list",
                                                   {"publicId": self.READY, "name": "Ready for agent"}), True),
            ("orchestrator move elsewhere", self.act(self.ORCH, "card.updated.list",
                                                    {"publicId": self.OTHER, "name": "In progress"}), False),
            ("orchestrator comment", self.act(self.ORCH, "card.updated.comment.added"), False),
            ("orchestrator label", self.act(self.ORCH, "card.updated.label.added"), False),
            ("other member move to ready", self.act("c-claude", "card.updated.list",
                                                   {"publicId": self.READY}), False),
            ("other member comment", self.act("x-codex", "card.updated.comment.added"), False),
        ]
        for name, act, expected in cases:
            with self.subTest(name):
                self.assertIs(
                    self.m.is_trigger_activity(act, self.TRIGGERS, self.ORCH, self.READY),
                    expected,
                )

    def test_entry_settled(self):
        cfg = self.cfg()
        now = datetime.now(self.m.ZoneInfo("UTC"))

        def stamp(seconds):
            return (now - timedelta(seconds=seconds)).isoformat()

        fresh_orch = [self.act(self.ORCH, "card.created", created=stamp(5))]
        old_orch = [self.act(self.ORCH, "card.created", created=stamp(60))]
        fresh_user = [self.act("u-human", "card.updated.comment.added", created=stamp(1))]
        self.assertFalse(self.m.entry_is_settled(fresh_orch, fresh_orch, self.TRIGGERS, cfg))
        self.assertTrue(self.m.entry_is_settled(old_orch, old_orch, self.TRIGGERS, cfg))
        self.assertTrue(self.m.entry_is_settled(fresh_user, fresh_user, self.TRIGGERS, cfg))


class BriefTest(WatcherTestBase):
    def test_session_title_unique_and_capped(self):
        cfg = self.cfg()
        title = self.m.session_title_for({"cardNumber": 161, "title": "x" * 200}, cfg)
        self.assertLessEqual(len(title), 100)
        self.assertTrue(title.startswith("KON-161 · xxx"))
        self.assertTrue(title.endswith(")"))
        empty = self.m.session_title_for({"cardNumber": 161, "title": ""}, cfg)
        self.assertTrue(empty.startswith("KON-161 ("))
        self.assertLessEqual(len(empty), 100)

    def test_render_template_double_braces_only(self):
        out = self.m.render_template(
            "{{card_ref}} and {{unknown}} {single} $SHELL_VAR",
            {"card_ref": "KON-1"},
        )
        self.assertEqual(out, "KON-1 and {{unknown}} {single} $SHELL_VAR")

    def test_build_brief_contains_contract(self):
        cfg = self.cfg()
        lock = cfg.lock_dir / "cid.json"
        brief = self.m.build_brief(
            cfg,
            {"cardNumber": 161, "publicId": "cid", "title": "Example card"},
            {"name": "Board", "publicId": "b1", "readyListName": "Ready for agent", "readyListPublicId": "ready"},
            [{"type": "card.created", "createdAt": "2026-12-18T19:25:43.756Z",
              "user": {"id": "h-hermes"}, "comment": "go"}],
            lock,
        )
        for needle in ["KON-161", "## Git isolation", "card-worktree", "rm -f " + str(lock),
                       "sessions rename", "$HERMES_SESSION_ID", "KON-161 · Example card ("]:
            with self.subTest(needle):
                self.assertIn(needle, brief)
        self.assertNotIn("{home}", brief)

    def test_missing_template_is_an_error(self):
        cfg = self.cfg(brief_template=Path(self.tmp.name) / "absent.md")
        with self.assertRaises(RuntimeError):
            self.m.build_brief(cfg, {"cardNumber": 1, "publicId": "c", "title": "t"},
                               {"name": "b", "publicId": "b", "readyListName": "r", "readyListPublicId": "r"},
                               [], Path(self.tmp.name) / "lock.json")


class RunnerLivenessTest(WatcherTestBase):
    def test_parse_unit_names_returns_base_names(self):
        out = (
            "kan-test-1.service loaded active running [systemd-run] x\n"
            "kan-agent-watch.service loaded activating start start y\n"
            "kan-test-2.service loaded active running z\n"
        )
        self.assertEqual(self.m.parse_unit_names(out, "kan-test-"), {"kan-test-1", "kan-test-2"})

    def test_systemd_mode_counts_boards_from_locks(self):
        cfg = self.cfg()
        cfg.lock_dir.mkdir(parents=True)
        (cfg.lock_dir / "cid1.json").write_text(json.dumps({"unit": "kan-test-1", "board": "b1"}))
        (cfg.lock_dir / "cid2.json").write_text(json.dumps({"unit": "kan-test-dead", "board": "b1"}))
        (cfg.lock_dir / "cid2.dead-1.json").write_text(json.dumps({"unit": "kan-test-1", "board": "b9"}))
        with patch.object(self.m, "running_units", return_value={"kan-test-1"}):
            ids, boards = self.m.running_orchestrators(cfg)
        self.assertEqual(ids, {"kan-test-1"})
        self.assertEqual(boards, {"b1": 1})

    def test_subprocess_mode_uses_live_pid_locks(self):
        cfg = self.m.load_config(self.write_config(runner="subprocess"))
        cfg.lock_dir.mkdir(parents=True)
        now = datetime.now(cfg.tzinfo)
        (cfg.lock_dir / "cid1.json").write_text(json.dumps(
            {"pid": os.getpid(), "board": "b2", "triggered_at": now.isoformat()}))
        old = (now - timedelta(hours=3)).isoformat()
        (cfg.lock_dir / "cid2.json").write_text(json.dumps(
            {"pid": 999999, "board": "b2", "triggered_at": old}))
        ids, boards = self.m.running_orchestrators(cfg)
        self.assertEqual(ids, {str(os.getpid())})
        self.assertEqual(boards, {"b2": 1})


class ConcurrencyLoopTest(WatcherTestBase):
    def setUp(self):
        super().setUp()
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def test_three_parallel_and_board_balance(self):
        cfg = self.cfg()

        cards = {
            "fnxr5q4r7b7s": {"publicId": "fnxr5q4r7b7s", "cardNumber": 201, "title": "b1 card A"},
            "kloplu90krgx": {"publicId": "kloplu90krgx", "cardNumber": 202, "title": "b1 card B"},
            "3dtylgvpdsf8": {"publicId": "3dtylgvpdsf8", "cardNumber": 203, "title": "b2 card C"},
            "aaaaaaaaaaaa": {"publicId": "aaaaaaaaaaaa", "cardNumber": 204, "title": "b3 card D"},
            "bbbbbbbbbbbb": {"publicId": "bbbbbbbbbbbb", "cardNumber": 205, "title": "b4 card E"},
        }
        by_board = {
            "b1": [cards["fnxr5q4r7b7s"], cards["kloplu90krgx"]],
            "b2": [cards["3dtylgvpdsf8"]],
            "b3": [cards["aaaaaaaaaaaa"]],
            "b4": [cards["bbbbbbbbbbbb"]],
        }
        boards = [{"publicId": bid, "name": bid, "readyListName": "Ready for agent",
                   "readyListPublicId": "ready"} for bid in by_board]
        spawned = []
        act = {"user": {"id": "u-human"}, "type": "card.updated.comment.added",
               "createdAt": "2026-12-19T00:00:00Z", "comment": "go"}

        class FakeApi:
            def __init__(self, base, token):
                pass

        def fake_spawn(cfg_arg, brief_path, card, card_id, lock):
            spawned.append((card["cardNumber"], card["publicId"], lock.get("unit")))
            return True, lock["unit"], {"unit": lock["unit"]}

        with patch.object(self.m, "load_credentials", return_value=("http://kan.test", "tok")), \
             patch.object(self.m, "Api", FakeApi), \
             patch.object(self.m, "resolve_workspace",
                          return_value=("ws", {"u-human": {"name": "W", "email": "me@test"},
                                               "h-hermes": {"name": "H", "email": "hermes@test"}})), \
             patch.object(self.m, "list_project_boards", return_value=boards), \
             patch.object(self.m, "ready_cards", side_effect=lambda api, board: by_board[board["publicId"]]), \
             patch.object(self.m, "card_activities", return_value=[act]), \
             patch.object(self.m, "running_orchestrators", return_value=(set(), {})), \
             patch.object(self.m, "spawn_orchestrator", side_effect=fake_spawn):
            rc = self.m.run(False, cfg)

        state = json.loads(cfg.state_file.read_text())
        self.assertEqual(rc, 0)
        self.assertEqual([n for n, _, _ in spawned], [201, 203, 204])
        self.assertEqual(state["waiting"].get("board:kloplu90krgx"), "b1")
        self.assertEqual(state["waiting"].get("slots:bbbbbbbbbbbb"), "full")
        self.assertEqual(set(state["cards"]), {"fnxr5q4r7b7s", "3dtylgvpdsf8", "aaaaaaaaaaaa"})
        locks = sorted(p.name for p in cfg.lock_dir.glob("*.json"))
        self.assertEqual(len(locks), 3)
        self.assertEqual(len(list(cfg.brief_dir.glob("*.md"))), 3)
        self.assertIn("event=wait_board", cfg.events_log.read_text())
        self.assertIn("event=wait_session", cfg.events_log.read_text())

    def test_dry_run_never_spawns(self):
        cfg = self.cfg()
        act = {"user": {"id": "u-human"}, "type": "card.updated.comment.added",
               "createdAt": "2026-12-19T00:00:00Z", "comment": "go"}
        card = {"publicId": "fnxr5q4r7b7s", "cardNumber": 201, "title": "card A"}
        board = {"publicId": "b1", "name": "b1", "readyListName": "Ready", "readyListPublicId": "ready"}

        class FakeApi:
            def __init__(self, base, token):
                pass

        def boom(*args, **kwargs):
            raise AssertionError("dry run must not spawn")

        with patch.object(self.m, "load_credentials", return_value=("http://kan.test", "tok")), \
             patch.object(self.m, "Api", FakeApi), \
             patch.object(self.m, "resolve_workspace",
                          return_value=("ws", {"u-human": {"name": "W", "email": "me@test"}})), \
             patch.object(self.m, "list_project_boards", return_value=[board]), \
             patch.object(self.m, "ready_cards", return_value=[card]), \
             patch.object(self.m, "card_activities", return_value=[act]), \
             patch.object(self.m, "spawn_orchestrator", side_effect=boom):
            rc = self.m.run(True, cfg)
        self.assertEqual(rc, 0)
        self.assertIn("event=dry_run_would_trigger", cfg.events_log.read_text())
        self.assertTrue(cfg.dryrun_state_file.exists())


class SessionReuseTest(WatcherTestBase):
    CARD = {"cardNumber": 7, "publicId": "cid", "title": "Card"}
    BOARD = {"name": "B", "publicId": "b1", "readyListName": "Ready", "readyListPublicId": "r"}

    def reuse_cfg(self):
        return self.cfg(sessions_reuse=True, followup_template=TEMPLATE.with_name("followup.md.tmpl"))

    def tick(self, cfg, comment):
        act = {"user": {"id": "u-human"}, "type": "card.updated.comment.added",
               "createdAt": datetime.now().isoformat() + "Z", "comment": comment}
        done = type("Done", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        with patch.object(self.m, "load_credentials", return_value=("http://kan.test", "tok")), \
             patch.object(self.m, "resolve_workspace", return_value=("ws", {"u-human": {"email": "me@test"}})), \
             patch.object(self.m, "list_project_boards", return_value=[self.BOARD]), \
             patch.object(self.m, "ready_cards", return_value=[self.CARD]), \
             patch.object(self.m, "card_activities", return_value=[act]), \
             patch.object(self.m, "running_orchestrators", return_value=(set(), {})), \
             patch.object(self.m, "resolve_runner", return_value="systemd"), \
             patch.object(self.m.subprocess, "run", return_value=done) as run:
            self.assertEqual(self.m.run(False, cfg), 0)
        for lock in cfg.lock_dir.glob("*.json"):
            lock.unlink()
        cmd = run.call_args.args[0]
        return cmd, Path(cmd[-1]).read_text()

    def test_off_by_default(self):
        cfg = self.cfg()
        self.assertFalse(cfg.sessions_reuse)
        cmd, brief = self.tick(cfg, "go")
        self.assertNotIn("--role", cmd)
        self.assertIn("starts a new session", brief)

    def test_first_followup_then_fresh(self):
        cfg = self.reuse_cfg()
        cmd, brief = self.tick(cfg, "go")
        self.assertIn("orchestrator", cmd)
        self.assertIn("## Git isolation", brief)
        self.assertIn("--card KON-7 --role ROLE", brief)
        self.assertNotIn("--max-context", cmd)
        self.assertIn("--max-context", self.m.card_agent_args(self.cfg(sessions_max_context=150_000), "K", "coder"))
        registry = cfg.state_dir / "sessions" / "KON-7.json"
        registry.parent.mkdir()
        registry.write_text('{"orchestrator|hermes|": {}}')
        cmd, brief = self.tick(cfg, "also fix the footer")
        self.assertNotIn("--new", cmd)
        self.assertTrue(brief.startswith("# Follow-up on KON-7"))
        self.assertIn("also fix the footer", brief)
        self.assertIn(".full.md", brief)
        self.assertNotIn("{{", brief)
        cmd, brief = self.tick(cfg, "Fresh session please")
        self.assertIn("--new", cmd)
        self.assertIn("## Git isolation", brief)


if __name__ == "__main__":
    unittest.main()
