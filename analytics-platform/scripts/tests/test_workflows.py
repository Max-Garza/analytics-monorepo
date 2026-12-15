"""The source document workflow asks for little and runs only commands the script accepts."""

import shlex
from pathlib import Path

import protect_main
import source_documents
from analytics_core import find_repo_root
from ruamel.yaml import YAML

WORKFLOW = YAML(typ="safe", pure=True).load(
    (find_repo_root(Path(__file__)) / ".github/workflows/source-documents.yml").read_text(
        encoding="utf-8"
    )
)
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
