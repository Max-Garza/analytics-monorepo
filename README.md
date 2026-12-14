# Analytics monorepo

A demonstration of how to structure and scale an analytics monorepo. The demo is deliberately
small: the structure is the point, and your warehouse and tools will probably differ.

It is being built in stages. So far it has the layout and engineering foundation; the domains,
data, pipelines and consumers are still to come.

## Conventions and example tools

The conventions are what to copy:

- One top-level folder per task type, each organized by business domain.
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

You need [git](https://git-scm.com/) and [`uv`](https://docs.astral.sh/uv/). `uv` installs the
right Python version itself.

```sh
git clone https://github.com/Max-Garza/analytics-monorepo.git
cd analytics-monorepo
uv sync
uv run pre-commit install
uv run python analytics-platform/scripts/check.py
```

## Workflow

1. Create a feature branch: `git switch -c <name>`.
2. Make the change. Follow the
   [engineering standards](analytics-platform/docs/engineering-standards.md).
3. Run the check command. It changes no source files; `uv run ruff format .` and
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

## Using the semantic model (suggested, not enforced)

- Prefer Cube for business metrics, so the same number matches everywhere.
- Reading marts directly is reasonable for row-level work, such as record lists, model
  training data and bulk extracts.
- Avoid reading raw or staging tables downstream, except for work like data quality analysis.
- If Cube controls access to sensitive data, remember that direct reads bypass it.
