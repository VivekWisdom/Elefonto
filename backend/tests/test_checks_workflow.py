"""The checks that GitHub runs by itself. The repo is public, so they get no secret and no more than
reading, and they never run a script that reaches a live service."""

import json
import re

import pytest

from elefonto.config import ROOT

TEXT = (ROOT / ".github/workflows/checks.yml").read_text("utf-8")


def only_reads(text: str) -> bool:
    code = re.sub(r"(^|\s)#.*", "", text)
    return (
        code.count("permissions:") == 1
        and "\npermissions:\n  contents: read\n\n" in code
        and "secrets" not in code
        and "pull_request_target" not in code
    )


def test_it_may_only_read_and_holds_no_secret():
    assert only_reads(TEXT)


@pytest.mark.parametrize(
    "added",
    [
        "    permissions: write-all\n",
        "    permissions: {contents: write}\n",
        "    secrets: inherit\n",
        "          KEY: ${{ secrets['X'] }}\n",
        "          KEY: ${{ toJSON(secrets) }}\n",
    ],
)
def test_more_than_reading_or_any_secret_is_noticed(added):
    assert not only_reads(TEXT.replace("    runs-on:", added + "    runs-on:", 1))


def test_every_action_is_pinned_to_a_commit():
    used = re.findall(r"uses: (\S+)(.*)", TEXT)
    assert used
    for action, comment in used:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action), action
        assert re.fullmatch(r" # v\d+\.\d+\.\d+", comment), action


def test_it_runs_no_script_of_ours():
    steps = [line for line in TEXT.splitlines() if not line.lstrip().startswith("#")]
    assert not [line for line in steps if "scripts" in line]


def test_older_runs_are_cancelled_and_no_job_runs_for_ever():
    assert "cancel-in-progress: true" in TEXT
    jobs = re.findall(r"^  (\w+):\n", TEXT.split("\njobs:\n")[1], re.MULTILINE)
    assert jobs == ["backend", "web", "mobile"]
    assert TEXT.count("timeout-minutes:") == len(jobs)


def test_pnpm_is_the_version_the_packages_name():
    for folder in ("web", "mobile"):
        package = json.loads((ROOT / folder / "package.json").read_text("utf-8"))
        assert package["packageManager"] == "pnpm@10.33.0"
        assert f"package_json_file: {folder}/package.json" in TEXT
