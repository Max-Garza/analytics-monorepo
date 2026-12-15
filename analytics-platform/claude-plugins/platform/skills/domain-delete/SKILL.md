---
name: domain-delete
description: Delete a business domain from this analytics monorepo, with its documentation and work.
disable-model-invocation: true
---

# Delete a domain

Work from the repository root. If `analytics-platform/scripts/manage.py` is not there, say
that this skill only works in the analytics monorepo, and stop.

`master` is reserved and cannot be deleted. To remove all the example content and start your
own repository, the `demo clear` command in the root `README.md` is the right tool; say so.

## 1. Preview

If you are on `main`, create a branch: `git switch -c delete-domain-<slug>`. Note any
uncommitted changes and tell the requester about them.

```sh
uv run python analytics-platform/scripts/manage.py domain delete "<slug>"
```

This changes nothing.

## 2. Clear what blocks it

If the script refuses, it names each line that depends on the domain. Show all of them, with a
proposed edit for each. A declared dependency or a source folder's primary domain is a decision
about ownership, so ask who takes it over. Edit only what the requester approves, then preview
again. Do not work around a refusal by deleting anything by hand.

## 3. Confirm

Show the whole preview, and point out every file marked "cannot be restored from git". Ask for
confirmation and wait. If the requester declines, undo the edits you made in step 2, so that
nothing is left changed.

## 4. Delete

```sh
uv run python analytics-platform/scripts/manage.py domain delete "<slug>" --yes
```

## 5. Look for what the script cannot see

The script matches full paths only. Search the repository for relative links to the deleted
folders, and for the domain's identifier and name in prose, configuration and code. Report what
you find and ask before changing it.

## 6. Verify

```sh
uv run python analytics-platform/scripts/manage.py validate
uv run python analytics-platform/scripts/check.py
```

Report what was removed and the result of both. If either fails, the deletion is not complete.
Leave the changes on the branch for the requester to review; commit only if asked.
