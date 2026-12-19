"""Offline tests for bin/card-worktree in a throwaway git repository.

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "bin" / "card-worktree"


def run(cmd, cwd=None, env=None, check=True):
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise AssertionError(f"{cmd} -> {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    return proc


class CardWorktreeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name)
        self.home = t / "home"
        (self.home / "workspace" / "tmp").mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.home),
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        self.env.pop("KAW_WORKTREE_ROOT", None)
        origin = t / "origin.git"
        run(["git", "init", "--bare", "-q", "-b", "main", str(origin)], env=self.env)
        seed = t / "seed"
        run(["git", "clone", "-q", str(origin), str(seed)], env=self.env)
        (seed / "README.md").write_text("hello\n")
        run(["git", "add", "README.md"], cwd=seed, env=self.env)
        run(["git", "commit", "-qm", "init"], cwd=seed, env=self.env)
        run(["git", "push", "-q", "origin", "main"], cwd=seed, env=self.env)
        run(["git", "push", "-q", "origin", "main:refs/heads/feat/only-origin"], cwd=seed, env=self.env)
        self.clone = t / "repo"
        run(["git", "clone", "-q", str(origin), str(self.clone)], env=self.env)
        run(["git", "branch", "feat/local-branch", "origin/main"], cwd=self.clone, env=self.env)

    def test_local_branch_and_idempotence(self):
        first = run([HELPER, str(self.clone), "feat/local-branch", "KON-901"], env=self.env).stdout.strip()
        expected = self.home / "workspace/tmp/KON-901/wt-repo"
        self.assertEqual(Path(first), expected)
        self.assertEqual(run(["git", "-C", first, "branch", "--show-current"], env=self.env).stdout.strip(),
                         "feat/local-branch")
        second = run([HELPER, str(self.clone), "feat/local-branch", "KON-901"], env=self.env).stdout.strip()
        self.assertEqual(second, first)

    def test_origin_only_branch(self):
        path = run([HELPER, str(self.clone), "feat/only-origin", "KON-902"], env=self.env).stdout.strip()
        self.assertEqual(run(["git", "-C", path, "branch", "--show-current"], env=self.env).stdout.strip(),
                         "feat/only-origin")

    def test_new_branch_from_origin_main(self):
        path = run([HELPER, str(self.clone), "fix/issue-999-new", "KON-903"], env=self.env).stdout.strip()
        head = run(["git", "-C", path, "rev-parse", "HEAD"], env=self.env).stdout.strip()
        main = run(["git", "-C", str(self.clone), "rev-parse", "origin/main"], env=self.env).stdout.strip()
        self.assertEqual(head, main)
        self.assertEqual(run(["git", "branch", "--show-current"], cwd=self.clone, env=self.env).stdout.strip(),
                         "main")

    def test_same_branch_second_worktree_refused(self):
        run([HELPER, str(self.clone), "feat/only-origin", "KON-902"], env=self.env)
        proc = run([HELPER, str(self.clone), "feat/only-origin", "KON-904"], env=self.env, check=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("already", (proc.stdout + proc.stderr).lower())

    def test_concurrent_creations(self):
        procs = [subprocess.Popen([HELPER, str(self.clone), f"feat/par-{i}", f"KON-91{i}"],
                                  env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for i in range(3)]
        outs = [p.communicate() for p in procs]
        self.assertTrue(all(p.returncode == 0 for p in procs), outs)
        self.assertTrue(all(out[0].strip() for out in outs), outs)

    def test_worktree_root_env_override(self):
        alt = Path(self.tmp.name) / "elsewhere"
        env = dict(self.env, KAW_WORKTREE_ROOT=str(alt))
        path = run([HELPER, str(self.clone), "feat/local-branch", "KON-905"], env=env).stdout.strip()
        self.assertEqual(Path(path), alt / "KON-905" / "wt-repo")

    def test_portable_mkdir_lock_fallback(self):
        # macOS has no flock: KAW_NO_FLOCK=1 forces the mkdir spin-lock path here.
        env = dict(self.env, KAW_NO_FLOCK="1")
        procs = [subprocess.Popen([HELPER, str(self.clone), f"feat/nolock-{i}", f"KON-92{i}"],
                                  env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for i in range(3)]
        outs = [p.communicate() for p in procs]
        self.assertTrue(all(p.returncode == 0 for p in procs), outs)
        self.assertTrue(all(out[0].strip() for out in outs), outs)
        lock_dir = self.home / "workspace" / "tmp" / ".card-worktree.lock.d"
        self.assertFalse(lock_dir.exists())


if __name__ == "__main__":
    unittest.main()
