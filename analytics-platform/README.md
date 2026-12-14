# Analytics platform

Items that cross teams and domains: shared libraries (`libs/`), repository scripts (`scripts/`) and standards (`docs/`).

`scripts/manage.py` adds, deletes and validates domains and tasks, checks that every folder
organized by source declares an owner, and clears the demo content;
the root [README](../README.md#commands) lists its commands. `scripts/check.py` runs every
quality gate.
`scripts/pipeline.py` runs, serves and verifies the pipeline, which spans several tasks.
