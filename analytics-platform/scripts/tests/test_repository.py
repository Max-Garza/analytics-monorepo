"""Checks on this repository itself, so that the check command and CI enforce ownership."""

import subprocess
from pathlib import Path

import manage
import operations
import pytest
import repository
from analytics_core import find_repo_root

ROOT = find_repo_root(Path(__file__))
THROWAWAY = "scaling-check"


def test_domains_tasks_and_code_owners_are_consistent() -> None:
    """Failures list every problem; ``manage.py validate`` gives the same list."""
    assert operations.validate(repository.read_snapshot(ROOT)) == []


def test_a_dependent_domain_protects_hr_and_can_be_removed_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Scale a copy of the repository to a second domain that depends on HR, then undo it."""
    for name in repository.read_snapshot(ROOT):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes((ROOT / name).read_bytes())
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)

    def run(*args: str) -> int:
        return manage.main(["--root", str(tmp_path), *args])

    def contents() -> dict[str, bytes]:
        return {name: (tmp_path / name).read_bytes() for name in repository.read_snapshot(tmp_path)}

    before = contents()
    assert (
        run(
            *("domain", "onboard", THROWAWAY),
            *("--name", "Scaling check", "--description", "Temporary."),
            *("--business-owner", "Nobody", "--code-owner", "@nobody"),
        )
        == 0
    )
    registry, _ = operations.parse_registry(repository.read_snapshot(tmp_path))
    work = f"{registry.locations()[0]}/{THROWAWAY}/uses-hr"
    (tmp_path / work).mkdir(parents=True)
    (tmp_path / work / "ownership.yml").write_text("secondary_domains:\n  - hr\n", encoding="utf-8")
    assert run("codeowners") == 0
    assert run("validate") == 0

    with_dependency = contents()
    assert run("domain", "delete", "hr", "--yes") == 1
    assert f"{work}/ownership.yml: declares 'hr'" in capsys.readouterr().err
    assert contents() == with_dependency

    assert run("domain", "delete", THROWAWAY, "--yes") == 0
    assert contents() == before
