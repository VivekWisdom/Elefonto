"""`scripts/deploy.sh test-worker` may never touch the live site. `lk` and `vercel` are made up here."""

import os
import subprocess

import pytest

from elefonto.config import ROOT

LIVE = (ROOT / "backend/livekit.toml").read_text(encoding="utf-8")


@pytest.fixture
def deploy(tmp_path):
    """The script in a small repo of its own, with programs that only write down what they are asked."""
    home, tools, log = tmp_path / "repo", tmp_path / "bin", tmp_path / "log"
    for folder in (home / "scripts", home / "backend", tools):
        folder.mkdir(parents=True)
    script = (ROOT / "scripts/deploy.sh").read_text(encoding="utf-8")
    (home / "scripts/deploy.sh").write_text(script, encoding="utf-8")
    (home / "backend/livekit.toml").write_text(LIVE, encoding="utf-8")
    (home / "app.config.json").write_text("{}", encoding="utf-8")
    for tool in ("lk", "vercel"):
        made = tools / tool
        made.write_text(
            f'#!/bin/sh\necho "{tool} $*" >> {log}\ncat livekit.toml >> {log} 2>/dev/null\nexit 0\n'
        )
        made.chmod(0o755)
    kept = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env = kept | {"PATH": f"{tools}:{os.environ['PATH']}", "HOME": str(tmp_path)}
    who = ["-c", "user.name=a", "-c", "user.email=a@example.test"]
    for git in (["init", "-q"], ["add", "-A"], [*who, "commit", "-qm", "all"]):
        subprocess.run(["git", *git], cwd=home, env=env, check=True)

    def run(what: str, **more) -> tuple[int, str, str]:
        done = subprocess.run(
            ["sh", "scripts/deploy.sh", what],
            cwd=home,
            env=env | more,
            capture_output=True,
            check=False,
            text=True,
        )
        return done.returncode, done.stdout, log.read_text() if log.exists() else ""

    return run


def test_the_test_worker_goes_to_its_own_project_and_nothing_else_moves(deploy):
    code, _, asked = deploy("test-worker", TEST_AGENT="CA_made_up")
    assert code == 0 and "vercel" not in asked
    assert "elefonto-staging" in asked and "CA_made_up" in asked
    live = [line.split('"')[1] for line in LIVE.splitlines() if '"' in line]
    assert len(live) == 2 and not any(each in asked for each in live)


@pytest.mark.parametrize("agent", ["", "nonsense", LIVE.split('id = "')[1].split('"')[0]])
def test_without_an_id_or_with_the_live_one_nothing_happens(deploy, agent):
    code, said, asked = deploy("test-worker", TEST_AGENT=agent)
    assert code == 1 and asked == "" and "Nothing was changed" in said


def test_the_live_worker_is_still_the_live_one(deploy):
    code, _, asked = deploy("worker", TEST_AGENT="CA_made_up")
    assert code == 0 and "vercel" not in asked and "elefonto-staging" not in asked
    assert LIVE.strip() in asked


def test_a_wrong_word_deploys_nothing(deploy):
    code, _, asked = deploy("staging")
    assert code == 1 and asked == ""
