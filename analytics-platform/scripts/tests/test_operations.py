"""Tests for planning onboarding and deletion, without touching disk."""

from collections.abc import Callable

import operations
import pytest
from codeowners import CODEOWNERS

BETA = {
    "name": "Beta",
    "description": "The second domain.",
    "business_owners": ["Beta lead"],
    "code_owners": ["@beta-owner"],
}


def apply(files: dict[str, str], plan: operations.Plan) -> dict[str, str]:
    """Return the snapshot as it would be after the plan."""
    prefixes = tuple(f"{folder}/" for folder in plan.removes)
    kept = {path: text for path, text in files.items() if not path.startswith(prefixes)}
    return {**kept, **plan.writes}


def refusal(call: Callable[[], object]) -> str:
    """Run an operation that must be refused and return the reasons."""
    with pytest.raises(operations.RefusedError) as caught:
        call()
    return str(caught.value)


@pytest.fixture
def synced(snapshot: dict[str, str]) -> dict[str, str]:
    """A snapshot that passes validation."""
    return apply(snapshot, operations.plan_sync(snapshot))


def test_sync_creates_missing_folders_and_code_owners(snapshot: dict[str, str]) -> None:
    """After syncing there is nothing left to report or to do."""
    del snapshot["reports/alpha/README.md"]

    result = apply(snapshot, operations.plan_sync(snapshot))

    assert operations.validate(result) == []
    assert operations.plan_sync(result) == operations.Plan({}, ())


def test_validate_reports_stale_code_owners(synced: dict[str, str]) -> None:
    """A hand edit is caught, and the message says how to fix it."""
    synced[CODEOWNERS] += "* @someone\n"

    [problem] = operations.validate(synced)

    assert "manage.py codeowners" in problem
    assert operations.validate(apply(synced, operations.plan_codeowners(synced))) == []


@pytest.mark.parametrize("plan", [operations.plan_sync, operations.plan_codeowners])
def test_bad_ownership_file_stops_changes(plan: Callable, synced: dict[str, str]) -> None:
    """A dependency that cannot be read must not be silently dropped."""
    synced["reports/master/ownership.yml"] = "secondry_domains: [alpha]"

    assert "unknown field" in refusal(lambda: plan(synced))
    assert "unknown field" in refusal(lambda: operations.plan_delete_domain(synced, "alpha"))


def test_onboarded_domain_is_complete_and_comments_survive(synced: dict[str, str]) -> None:
    """The result passes validation with no further edits."""
    result = apply(synced, operations.plan_onboard_domain(synced, "beta", **BETA))

    assert operations.validate(result) == []
    assert "reports/beta/README.md" in result
    assert "apps/screens/beta/README.md" in result
    registry = result["domains/registry.yml"]
    assert "# Kept comment." in registry
    assert "# kept too" in registry
    assert '"@beta-owner"' in registry


def test_deleting_an_onboarded_domain_restores_the_repository(synced: dict[str, str]) -> None:
    """Onboarding then deleting leaves every file as it was."""
    added = apply(synced, operations.plan_onboard_domain(synced, "beta", **BETA))

    assert apply(added, operations.plan_delete_domain(added, "beta")) == synced


@pytest.mark.parametrize(
    ("slug", "changes", "occupied", "expected"),
    [
        ("alpha", {}, (), "already in domains/registry.yml"),
        ("Beta", {}, (), "lowercase words"),
        ("beta", {}, ("reports/beta",), "reports/beta/ already has content"),
        ("beta", {"description": " "}, (), "'description' is required"),
        ("beta", {"code_owners": ["beta"]}, (), "not a GitHub handle"),
        ("beta", {"business_owners": []}, (), "non-empty list"),
    ],
)
def test_refused_domain_onboarding(
    slug: str, changes: dict, occupied: tuple, expected: str, synced: dict[str, str]
) -> None:
    """Taken names, occupied folders and incomplete details are all refused."""
    details = {**BETA, **changes, "occupied": occupied}

    assert expected in refusal(lambda: operations.plan_onboard_domain(synced, slug, **details))


@pytest.mark.parametrize("folders", [["."], ["inner/deep"], []])
def test_onboarded_task_is_complete(folders: list[str], synced: dict[str, str]) -> None:
    """A task with or without domain folders passes validation."""
    plan = operations.plan_onboard_task(
        synced, "exports", description="Files sent out.", domain_folders=folders
    )
    result = apply(synced, plan)

    assert operations.validate(result) == []
    assert ("exports/README.md" in result) and ("tasks/exports/README.md" in result)
    assert apply(result, operations.plan_delete_task(result, "exports")) == synced


@pytest.mark.parametrize(
    ("slug", "description", "folders", "exists", "expected"),
    [
        ("apps", "x", ["."], False, "already in tasks/registry.yml"),
        ("domains", "x", ["."], False, "platform folder"),
        ("exports", "x", ["."], True, "already exists"),
        ("exports", " ", ["."], False, "description is required"),
        ("exports", "x", ["../up"], False, "folder path inside the task"),
    ],
)
def test_refused_task_onboarding(
    slug: str,
    description: str,
    folders: list[str],
    exists: bool,
    expected: str,
    synced: dict[str, str],
) -> None:
    """Taken names and unusable details are refused."""
    reason = refusal(
        lambda: operations.plan_onboard_task(
            synced, slug, description=description, domain_folders=folders, exists=exists
        )
    )

    assert expected in reason


def test_delete_is_refused_for_a_declared_dependency(synced: dict[str, str]) -> None:
    """Work elsewhere that names the domain as secondary protects it."""
    synced["reports/master/shared/ownership.yml"] = "secondary_domains: [alpha]"

    reason = refusal(lambda: operations.plan_delete_domain(synced, "alpha"))

    assert "reports/master/shared/ownership.yml: declares 'alpha'" in reason


@pytest.mark.parametrize(
    "mention", ["domains/alpha", "../reports/alpha/query.sql", "apps/screens/alpha/"]
)
def test_delete_is_refused_for_a_path_reference(mention: str, synced: dict[str, str]) -> None:
    """The message names the file and line."""
    synced["loads/notes.md"] = f"# Notes\nSee {mention}\n"

    reason = refusal(lambda: operations.plan_delete_domain(synced, "alpha"))

    assert reason.startswith("loads/notes.md:2: refers to ")


def test_longer_names_and_the_targets_own_files_do_not_block(synced: dict[str, str]) -> None:
    """Look-alike paths and references from inside the domain are not dependencies."""
    synced["loads/notes.md"] = "domains/alphabet reports/alpha-two old-reports/alpha alpha\n"
    synced["reports/alpha/notes.md"] = "See domains/alpha\n"
    synced["reports/alpha/work/ownership.yml"] = "secondary_domains: [master]"

    plan = operations.plan_delete_domain(synced, "alpha")

    assert plan.removes == ("domains/alpha", "reports/alpha", "apps/screens/alpha")
    assert "@alpha-owner" not in plan.writes[CODEOWNERS]


@pytest.mark.parametrize(
    ("slug", "expected"), [("master", "reserved"), ("nobody", "not a registered domain")]
)
def test_refused_domain_deletion(slug: str, expected: str, synced: dict[str, str]) -> None:
    """The reserved domain and unknown names cannot be deleted."""
    assert expected in refusal(lambda: operations.plan_delete_domain(synced, slug))


@pytest.mark.parametrize("mention", ["[apps](apps/README.md)", "see tasks/apps for more"])
def test_task_delete_is_refused_while_referenced(mention: str, synced: dict[str, str]) -> None:
    """A link into the task or its documentation blocks deletion."""
    synced["README.md"] = mention

    assert "README.md:1" in refusal(lambda: operations.plan_delete_task(synced, "apps"))


def test_task_delete_ignores_longer_names(synced: dict[str, str]) -> None:
    """Another folder that merely ends with the task's name is not a reference."""
    synced["README.md"] = "web-apps/ tasks/apps-old apps"

    assert operations.plan_delete_task(synced, "apps").removes == ("apps", "tasks/apps")


def test_unknown_task_cannot_be_deleted(synced: dict[str, str]) -> None:
    """Deleting something unregistered is refused."""
    assert "not a registered task" in refusal(
        lambda: operations.plan_delete_task(synced, "nothing")
    )
