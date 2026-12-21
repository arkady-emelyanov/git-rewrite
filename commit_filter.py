#!/usr/bin/env python3
"""Print shell export statements for the current commit.

Used as the --env-filter of git filter-branch. Reads the plan from
$REWRITE_PLAN (JSON: {hash: {"date", "author_name", "author_email"}}) and
the original commit hash from $GIT_COMMIT. Prints shell export lines to
stdout; the shell evals them before the commit is created.
"""
import json
import os
import shlex

plan = json.load(open(os.environ["REWRITE_PLAN"]))
original = os.environ.get("GIT_COMMIT")
entry = plan.get(original)
if entry:
    for var, key in [
        ("GIT_AUTHOR_NAME", "author_name"),
        ("GIT_AUTHOR_EMAIL", "author_email"),
        ("GIT_COMMITTER_NAME", "author_name"),
        ("GIT_COMMITTER_EMAIL", "author_email"),
    ]:
        print(f"export {var}={shlex.quote(entry[key])}")
    for var in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE"):
        print(f"export {var}={shlex.quote(entry['date'])}")
