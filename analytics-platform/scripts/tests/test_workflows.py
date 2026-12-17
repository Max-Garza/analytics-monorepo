"""The workflows ask for little and run only commands the scripts accept."""

import shlex
from pathlib import Path

import manage
import protect_main
import pytest
import source_documents
from analytics_core import find_repo_root
from ruamel.yaml import YAML

FOLDER = find_repo_root(Path(__file__)) / ".github/workflows"


def load(name: str) -> dict:
    """Read one workflow file."""
    return YAML(typ="safe", pure=True).load((FOLDER / name).read_text(encoding="utf-8"))


WORKFLOW = load("source-documents.yml")
SCRIPT = "analytics-platform/scripts/source_documents.py"


def commands(job: str) -> list[list[str]]:
    """Return the script's arguments in each step that runs it, up to any pipe."""
    found = []
    for step in WORKFLOW["jobs"][job]["steps"]:
        words = shlex.split(step.get("run", ""))
        if SCRIPT in words:
            arguments = words[words.index(SCRIPT) + 1 :]
            found.append(arguments[: arguments.index("|")] if "|" in arguments else arguments)
    return found


def test_runs_weekly_on_request_and_on_pull_requests() -> None:
    """A pull request runs it only when the job or its inputs change."""
    triggers = WORKFLOW["on"]

    assert set(triggers) == {"schedule", "workflow_dispatch", "pull_request"}
    assert triggers["schedule"][0]["cron"].endswith(" * * 1")
    assert "_example-sops/**" in triggers["pull_request"]["paths"]


def test_only_the_writing_job_may_write_issues() -> None:
    """Nothing may write contents or pull requests."""
    jobs = WORKFLOW["jobs"]

    assert WORKFLOW["permissions"] == {"contents": "read"}
    assert jobs["preview"]["permissions"] == {"contents": "read", "issues": "read"}
    assert jobs["notify"]["permissions"] == {"contents": "read", "issues": "write"}
    assert jobs["preview"]["if"] == "github.event_name == 'pull_request'"
    assert jobs["notify"]["if"] == "github.event_name != 'pull_request'"
    assert "secrets." not in str(WORKFLOW)


def test_the_preview_never_writes() -> None:
    """Only the job that runs outside pull requests passes ``--yes``."""
    parser = source_documents.build_parser()

    [preview] = commands("preview")
    [notify] = commands("notify")

    assert not parser.parse_args(preview).yes
    assert parser.parse_args(notify).yes


def test_runs_that_write_cannot_overlap() -> None:
    """A scheduled and a manual run share a group; previews are grouped by pull request."""
    group = WORKFLOW["concurrency"]["group"]

    assert "github.event_name == 'pull_request' && github.ref || 'issue'" in group


def test_no_job_takes_the_required_checks_name() -> None:
    """A job with that name would satisfy the branch protection."""
    assert protect_main.REQUIRED_CHECK not in WORKFLOW["jobs"]


@pytest.fixture
def cleared_demo() -> dict:
    """The workflow that clears the demo, which clearing removes."""
    if not (FOLDER / "cleared-demo.yml").exists():
        pytest.skip("the demo has been cleared")
    return load("cleared-demo.yml")


def test_the_cleared_demo_job_starts_like_the_main_check(cleared_demo: dict) -> None:
    """The setup is repeated, so it must not drift; only the steps in between differ."""
    main_steps = load("check.yml")["jobs"][protect_main.REQUIRED_CHECK]["steps"]
    [job] = cleared_demo["jobs"].values()
    setup = len(main_steps) - 1

    assert job["steps"][:setup] == main_steps[:setup]
    assert job["steps"][-1] == main_steps[-1]


def test_the_cleared_demo_job_applies_the_documented_commands(cleared_demo: dict) -> None:
    """It clears for real, then adds a domain, with arguments the parser accepts."""
    [job] = cleared_demo["jobs"].values()
    runs = [shlex.split(step.get("run", "")) for step in job["steps"]]
    script = "analytics-platform/scripts/manage.py"
    clear, onboard = (
        manage.build_parser().parse_args(words[words.index(script) + 1 :])
        for words in runs
        if script in words
    )

    assert (clear.command, clear.action, clear.yes) == ("demo", "clear", True)
    assert (onboard.command, onboard.action) == ("domain", "onboard")


def test_the_cleared_demo_job_is_read_only_and_cannot_hide_a_failure(cleared_demo: dict) -> None:
    """It runs on every pull request and never stands in for the required check."""
    assert cleared_demo["on"] == {"pull_request": {"branches": ["main"]}}
    assert cleared_demo["permissions"] == {"contents": "read"}
    assert protect_main.REQUIRED_CHECK not in cleared_demo["jobs"]
    assert "continue-on-error" not in str(cleared_demo)
    assert "secrets." not in str(cleared_demo)
