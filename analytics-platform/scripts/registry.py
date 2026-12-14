"""Parse the domain and task registries and report everything inconsistent with them.

Pure functions only. A repository is passed in as a snapshot: a mapping of repository-relative
POSIX paths to file contents.
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError
from templates import DOMAIN_DOCUMENTS

DOMAIN_REGISTRY = "domains/registry.yml"
TASK_REGISTRY = "tasks/registry.yml"
OWNERSHIP_FILE = "ownership.yml"
RESERVED_DOMAIN = "master"
# Top-level folders that are not tasks. Hidden folders are ignored as well.
PLATFORM_FOLDERS = frozenset(
    {"_data-generation", "analytics-platform", "domains", "openspec", "tasks"}
)

_SLUG = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
_HANDLE = re.compile(r"@[\w.-]+(/[\w.-]+)?")
_DOMAIN_FIELDS = {"name", "description", "business_owners", "code_owners", "reserved"}
_TASK_FIELDS = {"domain_folders"}

Snapshot = Mapping[str, str]


@dataclass(frozen=True)
class Domain:
    """One business domain and who owns it."""

    slug: str
    name: str
    description: str
    business_owners: tuple[str, ...]
    code_owners: tuple[str, ...]
    reserved: bool = False


@dataclass(frozen=True)
class Task:
    """One task folder and where its domain folders belong, relative to it."""

    slug: str
    domain_folders: tuple[str, ...]

    def locations(self) -> tuple[str, ...]:
        """Return the repository paths that hold this task's domain folders."""
        return tuple(str(PurePosixPath(self.slug, folder)) for folder in self.domain_folders)


@dataclass(frozen=True)
class Registry:
    """Everything both registries declare."""

    platform_owners: tuple[str, ...] = ()
    domains: Mapping[str, Domain] = field(default_factory=dict)
    tasks: Mapping[str, Task] = field(default_factory=dict)

    def locations(self) -> tuple[str, ...]:
        """Return every repository path that holds domain folders."""
        return tuple(path for task in self.tasks.values() for path in task.locations())

    def domain_paths(self, slug: str) -> tuple[str, ...]:
        """Return every folder that belongs to one domain: its documentation, then its work."""
        return (f"domains/{slug}", *(f"{location}/{slug}" for location in self.locations()))


def is_slug(value: object) -> bool:
    """Say whether a value is lowercase words joined by hyphens."""
    return isinstance(value, str) and _SLUG.fullmatch(value) is not None


def parse_registry(files: Snapshot) -> tuple[Registry, list[str]]:
    """Read both registries, keeping what is usable and reporting what is not.

    Args:
        files: Repository snapshot.

    Returns:
        The registry and the problems found. Do not change the repository on the strength
        of a registry that came with problems.
    """
    problems: list[str] = []
    domain_data = _load_mapping(files, DOMAIN_REGISTRY, {"platform_owners", "domains"}, problems)
    task_data = _load_mapping(files, TASK_REGISTRY, {"tasks"}, problems)

    platform_owners = _owners(domain_data, "platform_owners", DOMAIN_REGISTRY, problems, True)
    domains = {}
    for slug, entry, where in _entries(domain_data, "domains", DOMAIN_REGISTRY, problems):
        domains[slug] = _parse_domain(slug, entry, where, problems)
    tasks = {}
    for slug, entry, where in _entries(task_data, "tasks", TASK_REGISTRY, problems):
        if slug in PLATFORM_FOLDERS:
            problems.append(f"{where}: is a platform folder, not a task")
            continue
        tasks[slug] = _parse_task(slug, entry, where, problems)

    if RESERVED_DOMAIN not in domains:
        problems.append(f"{DOMAIN_REGISTRY}: the '{RESERVED_DOMAIN}' domain is missing")
    elif not domains[RESERVED_DOMAIN].reserved:
        problems.append(f"{DOMAIN_REGISTRY}: '{RESERVED_DOMAIN}' must have 'reserved: true'")
    return Registry(platform_owners, domains, tasks), problems


def primary_domain(path: str, registry: Registry) -> str | None:
    """Return the domain whose folder contains this file, or None if no domain folder does."""
    for location in registry.locations():
        parts = PurePosixPath(path).parts
        depth = len(PurePosixPath(location).parts)
        inside = parts[:depth] == PurePosixPath(location).parts and len(parts) > depth + 1
        if inside and parts[depth] in registry.domains:
            return parts[depth]
    return None


def ownership_files(files: Snapshot) -> list[str]:
    """Return the paths of all ownership files."""
    return sorted(path for path in files if PurePosixPath(path).name == OWNERSHIP_FILE)


def parse_ownership(files: Snapshot, registry: Registry) -> tuple[dict[str, list[str]], list[str]]:
    """Read every ownership file.

    Args:
        files: Repository snapshot.
        registry: Parsed registries.

    Returns:
        The secondary domains declared by each valid file, keyed by its path, and the
        problems with the others.
    """
    declared: dict[str, list[str]] = {}
    problems: list[str] = []
    for path in ownership_files(files):
        primary = primary_domain(path, registry)
        if primary is None:
            problems.append(f"{path}: is not inside a domain folder")
            continue
        found: list[str] = []
        data = _load_mapping(files, path, {"secondary_domains"}, found)
        secondaries = data.get("secondary_domains")
        if not found and not isinstance(secondaries, list):
            found.append(f"{path}: 'secondary_domains' must be a list")
        for slug in secondaries if isinstance(secondaries, list) else []:
            if not isinstance(slug, str) or slug not in registry.domains:
                found.append(f"{path}: unknown domain '{slug}'")
            elif slug == primary:
                found.append(f"{path}: '{slug}' is already the primary domain")
            elif secondaries.count(slug) > 1:
                found.append(f"{path}: '{slug}' is listed twice")
        if found:
            problems.extend(dict.fromkeys(found))
        else:
            declared[path] = list(secondaries)
    return declared, problems


def check_structure(files: Snapshot, registry: Registry) -> list[str]:
    """Report folders and documents that do not match the registries.

    Args:
        files: Repository snapshot.
        registry: Parsed registries.

    Returns:
        One message per problem.
    """
    problems = []
    for slug in registry.domains:
        for document in DOMAIN_DOCUMENTS:
            if (path := f"domains/{slug}/{document}") not in files:
                problems.append(f"{path}: missing document for domain '{slug}'")
    for slug in registry.tasks:
        for path in (f"{slug}/README.md", f"tasks/{slug}/README.md"):
            if path not in files:
                problems.append(f"{path}: missing for task '{slug}'")

    for folder in sorted(_subfolders(files, "")):
        if not folder.startswith(".") and folder not in PLATFORM_FOLDERS | set(registry.tasks):
            problems.append(f"{folder}/: not a registered task or a platform folder")
    for parent, known in (("domains", registry.domains), ("tasks", registry.tasks)):
        for folder in sorted(_subfolders(files, parent) - set(known)):
            problems.append(f"{parent}/{folder}/: has no registry entry")

    for location in registry.locations():
        present = _subfolders(files, location)
        for slug in registry.domains:
            if slug not in present:
                problems.append(f"{location}/{slug}/: missing domain folder (run 'sync')")
        for folder in sorted(present - set(registry.domains)):
            problems.append(f"{location}/{folder}/: not a registered domain")
    return problems


def _subfolders(files: Snapshot, parent: str) -> set[str]:
    prefix = f"{parent}/" if parent else ""
    rest = (path[len(prefix) :] for path in files if path.startswith(prefix))
    return {tail.split("/", 1)[0] for tail in rest if "/" in tail}


def _load_mapping(files: Snapshot, path: str, allowed: set[str], problems: list[str]) -> dict:
    if path not in files:
        problems.append(f"{path}: file is missing")
        return {}
    try:
        data = YAML(typ="safe", pure=True).load(files[path])
    except YAMLError as error:
        problems.append(f"{path}: invalid YAML: {' '.join(str(error).split())}")
        return {}
    if not isinstance(data, dict):
        problems.append(f"{path}: must be a mapping")
        return {}
    problems.extend(f"{path}: unknown field '{key}'" for key in data if key not in allowed)
    return data


def _entries(
    data: dict, key: str, path: str, problems: list[str]
) -> Iterator[tuple[str, dict, str]]:
    entries = data.get(key)
    if not isinstance(entries, dict):
        problems.append(f"{path}: '{key}' must be a mapping")
        return
    for slug, entry in entries.items():
        where = f"{path}: {slug}"
        if not is_slug(slug):
            problems.append(f"{where}: identifier must be lowercase words joined by hyphens")
        elif not isinstance(entry, dict):
            problems.append(f"{where}: entry must be a mapping")
        else:
            yield slug, entry, where


def _owners(data: dict, key: str, where: str, problems: list[str], handles: bool) -> tuple:
    values = data.get(key)
    if not isinstance(values, list) or not values:
        problems.append(f"{where}: '{key}' must be a non-empty list")
        return ()
    valid = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{where}: '{key}' has an empty or non-text value")
        elif handles and not _HANDLE.fullmatch(value):
            problems.append(f"{where}: '{value}' in '{key}' is not a GitHub handle such as @name")
        else:
            valid.append(value)
    return tuple(valid)


def _parse_domain(slug: str, entry: dict, where: str, problems: list[str]) -> Domain:
    problems.extend(f"{where}: unknown field '{key}'" for key in entry if key not in _DOMAIN_FIELDS)
    texts = {}
    for key in ("name", "description"):
        value = entry.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{where}: '{key}' is required")
            value = ""
        texts[key] = value
    reserved = entry.get("reserved", False)
    if not isinstance(reserved, bool):
        problems.append(f"{where}: 'reserved' must be true or false")
    return Domain(
        slug,
        texts["name"],
        texts["description"],
        _owners(entry, "business_owners", where, problems, False),
        _owners(entry, "code_owners", where, problems, True),
        reserved is True,
    )


def _parse_task(slug: str, entry: dict, where: str, problems: list[str]) -> Task:
    problems.extend(f"{where}: unknown field '{key}'" for key in entry if key not in _TASK_FIELDS)
    folders = entry.get("domain_folders")
    if not isinstance(folders, list):
        problems.append(f"{where}: 'domain_folders' must be a list")
        return Task(slug, ())
    valid: list[str] = []
    for folder in folders:
        if folder != "." and not (
            isinstance(folder, str) and all(is_slug(part) for part in folder.split("/"))
        ):
            problems.append(f"{where}: '{folder}' is not '.' or a folder path inside the task")
        elif any(_overlaps(folder, other) for other in valid):
            problems.append(f"{where}: domain folder '{folder}' repeats or overlaps another")
        else:
            valid.append(folder)
    return Task(slug, tuple(valid))


def _overlaps(first: str, second: str) -> bool:
    a, b = PurePosixPath(first).parts, PurePosixPath(second).parts
    shorter = min(len(a), len(b))
    return a[:shorter] == b[:shorter]
