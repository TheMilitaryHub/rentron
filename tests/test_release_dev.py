"""Host and branch safety checks for the dev release shell script."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "release-dev.sh"
SHA = "a" * 40


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash"), "requires Linux Bash")
class ReleaseDevTests(unittest.TestCase):
    def run_release(self, hostname: str, git_sha: str):
        with tempfile.TemporaryDirectory() as directory:
            fake_bin = Path(directory)
            for name, body in {
                "hostname": f"#!/bin/sh\necho {hostname}\n",
                "git": f"#!/bin/sh\nif [ \"$1\" = rev-parse ]; then echo {git_sha}; fi\n",
                "docker": "#!/bin/sh\necho docker-was-called >&2\nexit 99\n",
            }.items():
                command = fake_bin / name
                command.write_text(body, encoding="utf-8")
                command.chmod(0o755)
            return subprocess.run(
                ["bash", str(SCRIPT), "preflight", SHA],
                env={**os.environ, "PATH": f"{fake_bin}:{os.environ['PATH']}"},
                capture_output=True,
                text=True,
                check=False,
            )

    def test_wrong_host_stops_before_docker(self):
        result = self.run_release("other-vm", SHA)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Wrong dev deployment host", result.stdout + result.stderr)
        self.assertNotIn("docker-was-called", result.stderr)

    def test_stale_dev_sha_stops_before_docker(self):
        result = self.run_release("maynard-doc-fed", "b" * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Release is no longer current dev", result.stdout + result.stderr)
        self.assertNotIn("docker-was-called", result.stderr)
