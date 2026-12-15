# Analytics monorepo

A demonstration of how to structure and scale an analytics monorepo. The demo is deliberately
small: the structure is the point, and your warehouse and tools will probably differ.

It is being built in stages. So far it has the layout, the engineering foundation, the domain
and task registries, the synthetic source data, the pipeline from that data to shared metrics,
templates for Streamlit apps and a first write tool; dashboards, analyses and other consumers
are still to come.

## Conventions and example tools

The conventions are what to copy:

- One top-level folder per task type, organized by business domain where that fits.
- Every piece of work has one primary owning domain and may declare others that depend on it.
- Shared code and cross-team items live in `analytics-platform/`.
- One set of quality standards and one check command for every folder.
- Changes reach `main` only through a pull request with passing checks.
- Scripts do anything that can be done deterministically; AI is used only at the edges.

The tools are replaceable examples: DuckDB, dbt, Cube and Streamlit for the data work; `uv`,
Ruff, SQLFluff, yamllint, pytest, pre-commit and GitHub Actions for development.

## Layout

| Folder | Work that belongs there |
|---|---|
| [`analytics-platform/`](analytics-platform/README.md) | Shared libraries, scripts, standards |
| [`domains/`](domains/registry.yml) | Which business domains exist, who owns them, how they work |
| [`tasks/`](tasks/registry.yml) | Which task folders exist and how each is organized |
| [`data-ingestion/`](data-ingestion/README.md) | Source-to-warehouse pipelines |
| [`data-modeling/`](data-modeling/README.md) | dbt models |
| [`semantic-modeling/`](semantic-modeling/README.md) | Cube semantic layer |
| [`business-intelligence/`](business-intelligence/README.md) | Dashboards and write tools |
| [`data-analysis/`](data-analysis/README.md) | One-off analyses |
| [`data-pulls/`](data-pulls/README.md) | Custom data requests |
| [`predictive-modeling/`](predictive-modeling/README.md) | Rule engines and machine learning |
| [`reverse-etl/`](reverse-etl/README.md) | Deliverables produced from warehouse data |
| [`_data-generation/`](_data-generation/README.md) | Synthetic source data |

## Setup

You need [git](https://git-scm.com/), [`uv`](https://docs.astral.sh/uv/) and
[Node.js](https://nodejs.org/) 20 or later, which Cube runs on. `uv` installs the right Python
version itself. No container runtime is needed.

```sh
git clone https://github.com/Max-Garza/analytics-monorepo.git
cd analytics-monorepo
uv sync
npm ci --prefix semantic-modeling
uv run pre-commit install
uv run python analytics-platform/scripts/check.py
```

Then generate the [source data](_data-generation/README.md) and run the pipeline:

```sh
uv run python -m data_generation generate
uv run python analytics-platform/scripts/pipeline.py run
```

The second command [loads the sources](data-ingestion/README.md), [builds and tests the
models](data-modeling/README.md) and, only if all of that succeeds, publishes each mart to
`data/published/` as Parquet. To query the metrics, [start Cube](semantic-modeling/README.md#run-it):

```sh
uv run python analytics-platform/scripts/pipeline.py serve
```

[Dashboards and write tools](business-intelligence/README.md) are Streamlit apps, run on this
machine only. For example:

```sh
uv run python -m streamlit run business-intelligence/templates/dashboard/app.py
```

## Workflow

1. Create a feature branch: `git switch -c <name>`.
2. Make the change. Follow the
   [engineering standards](analytics-platform/docs/engineering-standards.md).
3. Run the check command. It also runs the whole pipeline on a small temporary data set,
   leaving `data/` alone. It changes no source files; `uv run ruff format .` and
   `uv run ruff check --fix .` fix much of what it reports for Python.
4. Commit and open a pull request. CI runs the same check command.

The local hooks refuse commits on `main` and run the checks, but they can be skipped. What
actually protects `main` is a GitHub ruleset, applied once by a repository administrator
with the [`gh`](https://cli.github.com/) CLI:

```sh
uv run python analytics-platform/scripts/protect_main.py
```

It requires one approving review. If you are the only maintainer, add `--approvals 0`.
GitHub does not offer rulesets for private repositories on every plan.

## Domains and ownership

A domain is a distinct part of the business. The demo ships with one, `hr`. Every repository
also has `master`, which is reserved for master data and shared concepts. [`domains/registry.yml`](domains/registry.yml)
names each domain's owners, and [`tasks/registry.yml`](tasks/registry.yml) says where in each
task folder the domain folders belong.

Work lives in `<task>/<domain>/<work>/` (some tasks add a sub-type above the domain), and that
domain is its primary owner. When another domain depends on it, add an `ownership.yml` to the
work folder:

```yaml
secondary_domains:
  - master
```

It applies to everything beneath that folder, unless a deeper `ownership.yml` replaces it.

### Folders organized by source

Some work is organized by source system instead of by domain, such as ingestion. The task
registry names those locations under `source_folders`. The path does not say who owns each
folder inside them, so its `ownership.yml` must:

```yaml
primary_domain: master
secondary_domains:  # optional
  - hr
```

Only a source folder may name a `primary_domain`. Folders beneath it inherit that primary and
may declare their own `secondary_domains`.

### Commands

[Claude skills](analytics-platform/README.md#claude-skills) can guide you through adding,
editing and deleting domains and tasks. To run the commands yourself, use
`uv run python analytics-platform/scripts/manage.py <command>`:

| Command | What it does |
|---|---|
| `validate` | Lists every inconsistency. The check command runs the same validation |
| `sync` | Creates missing domain folders and regenerates code owners |
| `codeowners` | Regenerates `.github/CODEOWNERS`; run it after changing an `ownership.yml` |
| `domain onboard <slug> --name <name> --description <text> --business-owner <role> <name> <email> --code-owner <@handle>` | Adds a domain and its folders |
| `domain delete <slug>` | Lists what would be removed; add `--yes` to remove it |
| `task onboard <slug> --description <text>` | Adds a task; see `--domain-folders` in its `--help` |
| `task delete <slug>` | Lists what would be removed; add `--yes` to remove it |
| `demo clear` | Lists what [clearing the demo](#clearing-the-demo) would change; add `--yes` to apply |

Deleting is refused while work elsewhere declares the domain as secondary, a source folder
declares it as primary, or a file elsewhere mentions one of its paths; the message names each
line to change first. Only full paths are
recognised, so a relative link such as `../<domain>/` is not caught. `master` cannot be deleted.

Deleting a task also removes it from the workspace in `pyproject.toml`, and is refused while
another project depends on its package. Run `uv lock` afterwards.

### Clearing the demo

To start your own repository from this one:

```sh
uv run python analytics-platform/scripts/manage.py demo clear
uv run python analytics-platform/scripts/manage.py demo clear --yes
```

The first lists the changes; the second applies them. It removes the `hr` domain with its
documentation and work, resets `master` to what a newly added domain has, deletes the source
folders either of them owns, and deletes `data/`.
The structure, the platform and the data generator are untouched, so you can still generate the
demo data. It refuses once `hr` is gone, and while anything it would keep depends on what it
would remove.

### Copying this structure

Replace the handles in `domains/registry.yml` with your own and run `codeowners`: GitHub
ignores owners who have no access to the repository.

Replace the business owners too; the demo's are made up. Whatever you put there is public in a
public repository and stays in its history, even after you change it.

Code owners are listed but their review is not required, because a single maintainer cannot
approve their own pull request. With more than one maintainer, set `require_code_owner_review`
to `True` in `analytics-platform/scripts/protect_main.py` and run that script again.

## Using the semantic model (suggested, not enforced)

- Prefer Cube for business metrics, so the same number matches everywhere.
- Reading marts directly is reasonable for row-level work, such as record lists, model
  training data and bulk extracts.
- Avoid reading raw or staging tables downstream, except for work like data quality analysis.
- If Cube controls access to sensitive data, remember that direct reads bypass it.
