"""scripts/push_with_retry.sh against a local bare repository whose hook rejects the first pushes."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "push_with_retry.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(not BASH or not shutil.which("git"), reason="needs bash and git")

# Rejects a push while the counter file holds a number above zero, as GitHub did with its 500.
HOOK = """#!/bin/sh
n=$(cat "$(dirname "$0")/../rejections")
if [ "$n" -gt 0 ]; then
  echo $((n - 1)) > "$(dirname "$0")/../rejections"
  echo "Internal Server Error" >&2
  exit 1
fi
"""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _repos(tmp_path: Path, rejections: int) -> tuple[Path, Path]:
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    _git(tmp_path, "clone", "-q", str(remote), str(work))
    for k, v in {"user.name": "t", "user.email": "t@example.org", "commit.gpgsign": "false"}.items():
        _git(work, "config", k, v)
    (work / "a.txt").write_text("1\n")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-q", "-m", "first")
    _git(work, "push", "-q", "-u", "origin", "main")
    (remote / "rejections").write_text(f"{rejections}\n")
    hook = remote / "hooks" / "pre-receive"
    hook.write_text(HOOK, newline="\n")
    hook.chmod(0o755)
    (work / "a.txt").write_text("2\n")
    _git(work, "commit", "-q", "-am", "panel")
    return remote, work


def _push(work: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "PUSH_ATTEMPTS": "3", "PUSH_DELAY": "0"}
    return subprocess.run([BASH, SCRIPT.as_posix()], cwd=work, env=env, capture_output=True, text=True)


def test_three_rejections_fail_the_run_and_publish_nothing(tmp_path):
    remote, work = _repos(tmp_path, rejections=3)
    run = _push(work)
    assert run.returncode != 0
    assert "all 3 attempts failed" in run.stderr
    assert _git(remote, "log", "-1", "--format=%s", "main") == "first"
    assert (remote / "rejections").read_text().strip() == "0"  # tried exactly three times


def test_a_rejection_then_success_publishes(tmp_path):
    remote, work = _repos(tmp_path, rejections=1)
    run = _push(work)
    assert run.returncode == 0, run.stderr
    assert "published on attempt 2 of 3" in run.stderr
    assert _git(remote, "log", "-1", "--format=%s", "main") == "panel"


def test_a_commit_pushed_meanwhile_is_rebased_on(tmp_path):
    remote, work = _repos(tmp_path, rejections=1)
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(remote), str(other))
    for k, v in {"user.name": "t", "user.email": "t@example.org", "commit.gpgsign": "false"}.items():
        _git(other, "config", k, v)
    (other / "b.txt").write_text("luz\n")
    _git(other, "add", "b.txt")
    _git(other, "commit", "-q", "-m", "luz")
    (remote / "rejections").write_text("0\n")
    _git(other, "push", "-q")
    (remote / "rejections").write_text("1\n")
    run = _push(work)
    assert run.returncode == 0, run.stderr
    assert _git(remote, "log", "--format=%s", "main").splitlines() == ["panel", "luz", "first"]
