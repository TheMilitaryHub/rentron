"""Off-host backup helpers: deploy/state_snapshot.py and deploy/backup-rentron.sh."""

import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
_spec = importlib.util.spec_from_file_location("state_snapshot", DEPLOY / "state_snapshot.py")
state_snapshot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(state_snapshot)


def make_db(path, rows, wal=False):
    conn = sqlite3.connect(path)
    if wal:
        conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE t (v TEXT)")
    conn.executemany("INSERT INTO t VALUES (?)", [(r,) for r in rows])
    conn.commit()
    return conn


class StateSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "state"
        (self.src / "data").mkdir(parents=True)
        make_db(self.src / "xp.db", ["a", "b"]).close()
        (self.src / "responses.json").write_text('{"k": 1}', encoding="utf-8")
        (self.src / "data" / "notes.txt").write_text("hello", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self, path):
        conn = sqlite3.connect(path)
        try:
            return [r[0] for r in conn.execute("SELECT v FROM t ORDER BY v")]
        finally:
            conn.close()

    def test_snapshot_copies_tree_and_verifies(self):
        dest = self.dir / "snap"
        manifest = state_snapshot.snapshot(self.src, dest)
        paths = {e["path"]: e for e in manifest["files"]}
        self.assertEqual(set(paths), {"xp.db", "responses.json", "data/notes.txt"})
        self.assertEqual(paths["xp.db"]["sqlite"], "ok")
        self.assertNotIn("sqlite", paths["responses.json"])
        self.assertEqual(self.rows(dest / "xp.db"), ["a", "b"])
        self.assertEqual((dest / "data" / "notes.txt").read_text(encoding="utf-8"), "hello")
        self.assertEqual(state_snapshot.verify(dest), (3, 1))
        self.assertEqual(oct((dest / state_snapshot.MANIFEST).stat().st_mode & 0o777), "0o600")

    def test_live_wal_database_is_copied_consistently_without_sidecars(self):
        conn = make_db(self.src / "data" / "live.db", ["committed"], wal=True)
        try:
            conn.execute("INSERT INTO t VALUES ('in-wal')")
            conn.commit()  # lives in live.db-wal until a checkpoint
            self.assertTrue((self.src / "data" / "live.db-wal").exists())
            dest = self.dir / "snap"
            state_snapshot.snapshot(self.src, dest)
        finally:
            conn.close()
        self.assertEqual(self.rows(dest / "data" / "live.db"), ["committed", "in-wal"])
        self.assertFalse((dest / "data" / "live.db-wal").exists())
        self.assertFalse((dest / "data" / "live.db-shm").exists())

    def test_refuses_non_empty_destination(self):
        dest = self.dir / "snap"
        dest.mkdir()
        (dest / "x").write_text("x", encoding="utf-8")
        with self.assertRaises(state_snapshot.SnapshotError):
            state_snapshot.snapshot(self.src, dest)

    def test_verify_detects_changed_and_missing_files(self):
        dest = self.dir / "snap"
        state_snapshot.snapshot(self.src, dest)
        (dest / "responses.json").write_text("tampered", encoding="utf-8")
        (dest / "data" / "notes.txt").unlink()
        with self.assertRaises(state_snapshot.SnapshotError) as caught:
            state_snapshot.verify(dest)
        self.assertIn("responses.json: checksum differs", str(caught.exception))
        self.assertIn("data/notes.txt: missing", str(caught.exception))

    def test_cli_exit_codes(self):
        dest = self.dir / "snap"
        self.assertEqual(state_snapshot.main(["snapshot", str(self.src), str(dest)]), 0)
        self.assertEqual(state_snapshot.main(["verify", str(dest)]), 0)
        self.assertEqual(state_snapshot.main(["verify", str(self.dir / "nowhere")]), 1)
        self.assertEqual(state_snapshot.main(["bogus"]), 1)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash") and shutil.which("flock"), "requires Linux Bash and flock")
class BackupScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.root = self.dir / "srv"
        (self.root / "state").mkdir(parents=True)
        (self.root / "backups").mkdir()
        make_db(self.root / "state" / "xp.db", ["a"]).close()
        (self.root / ".env").write_text("SECRET=1\n", encoding="utf-8")
        (self.root / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
        for day in range(1, 14):
            (self.root / "backups" / f"state-202612{day:02d}T000000Z.tgz").write_text("x", encoding="utf-8")
        (self.root / "backups" / "env-20261213T000000Z.bak").write_text("x", encoding="utf-8")
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        self.log = self.dir / "restic.log"
        self.capture = self.dir / "captured"
        restic = self.bin / "restic"
        restic.write_text(
            "#!/bin/bash\n"
            f'echo "$*" >> "{self.log}"\n'
            '[ -n "$FAKE_RESTIC_FAIL" ] && [ "$1" = "$FAKE_RESTIC_FAIL" ] && exit 3\n'
            f'if [ "$1" = backup ]; then cp -r "${{@: -1}}" "{self.capture}"; fi\n'
            "exit 0\n",
            encoding="utf-8",
        )
        restic.chmod(0o755)
        self.pushes = self.dir / "pushes.log"
        curl = self.bin / "curl"
        curl.write_text(f'#!/bin/bash\necho "$*" >> "{self.pushes}"\nexit 0\n', encoding="utf-8")
        curl.chmod(0o755)
        self.restic_env = self.dir / "restic.env"
        self.restic_env.write_text("export RESTIC_REPOSITORY=/nowhere\n", encoding="utf-8")
        self.config = self.dir / "backup.conf"
        self.config.write_text(
            f"RENTRON_ROOT={self.root}\nRENTRON_BACKUP_TAG=rentron-test\n"
            f"RESTIC_ENV_FILE={self.restic_env}\nRENTRON_KEEP_LOCAL_ARCHIVES=10\n"
            f"RENTRON_BACKUP_STAGING={self.dir}\nRENTRON_BACKUP_LOCK_DIR={self.dir}\n"
            "RENTRON_BACKUP_PUSH_URL=http://kuma.test/api/push/token\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def run_backup(self, **env):
        return subprocess.run(
            ["bash", str(DEPLOY / "backup-rentron.sh"), str(self.config)],
            env={**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", **env},
            capture_output=True, text=True, timeout=60,
        )

    def test_backs_up_snapshot_env_and_compose_then_prunes(self):
        result = self.run_backup()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(calls[0], "cat config")
        self.assertTrue(calls[1].startswith("backup --tag rentron-test "))
        self.assertEqual(calls[2], "forget --tag rentron-test --keep-daily 14 --keep-weekly 8 --keep-monthly 6 --prune")
        self.assertEqual(sorted(p.name for p in self.capture.iterdir()), ["compose.yaml", "env", "state"])
        manifest = json.loads((self.capture / "state" / "SNAPSHOT.json").read_text(encoding="utf-8"))
        self.assertEqual([e["path"] for e in manifest["files"]], ["xp.db"])
        archives = sorted(p.name for p in (self.root / "backups").glob("state-*.tgz"))
        self.assertEqual(len(archives), 10)
        self.assertEqual(archives[0], "state-20261204T000000Z.tgz")  # oldest three removed
        self.assertTrue((self.root / "backups" / "env-20261213T000000Z.bak").exists())
        self.assertFalse((self.dir / "rentron-backup-rentron-test").exists())  # staging cleaned

    def test_unreachable_repository_fails_before_touching_anything(self):
        result = self.run_backup(FAKE_RESTIC_FAIL="cat")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FAILED", result.stdout)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(), ["cat config"])
        self.assertEqual(len(list((self.root / "backups").glob("state-*.tgz"))), 13)

    def push_statuses(self):
        if not self.pushes.exists():
            return []
        return [line.split("status=")[1].split()[0] for line in self.pushes.read_text(encoding="utf-8").splitlines()]

    def test_success_pushes_up_once(self):
        self.assertEqual(self.run_backup().returncode, 0)
        self.assertEqual(self.push_statuses(), ["up"])

    def test_missing_restic_env_file_still_reports_failure(self):
        # bash exits on `source` of a missing file without running the ERR trap
        self.restic_env.unlink()
        result = self.run_backup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FAILED", result.stdout)
        self.assertEqual(self.push_statuses(), ["down"])

    def test_failed_backup_keeps_local_archives_and_cleans_staging(self):
        result = self.run_backup(FAKE_RESTIC_FAIL="backup")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.push_statuses(), ["down"])
        self.assertEqual(len(list((self.root / "backups").glob("state-*.tgz"))), 13)
        self.assertFalse((self.dir / "rentron-backup-rentron-test").exists())


if __name__ == "__main__":
    unittest.main()
