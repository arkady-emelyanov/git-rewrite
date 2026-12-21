# git-rewrite

Rewrite the commit dates of a repository so history spreads naturally across
`[start-date, now]` instead of one clump.

## Usage

```sh
python3 rewrite_history.py list [--repo PATH]
python3 rewrite_history.py authors [--repo PATH]
python3 rewrite_history.py authors replace OLD NEW EMAIL
python3 rewrite_history.py rewrite --start-date YYYY-MM-DD [--repo PATH] [--dry-run]
```

- `list` — list commits (index, date, author, subject)
- `authors` — list authors with commit counts
- `authors replace OLD NEW EMAIL` — record a mapping in `authors.json`
  (untracked; see `authors.example.json` for the format, email is required)
- `rewrite` — rewrite author+committer dates (and mapped authors) in place;
  `--dry-run` prints the plan without rewriting

The repo defaults to the current directory; use `--repo` to target another.

## Distribution model

Deterministic (hash of each commit hash):

- commits spread from `start-date` midnight PST to now, oldest at the start
  and newest at now, with a per-commit random offset so the spacing is
  irregular, not a regular grid
- time of day: regular commits 8:00–23:00, merge commits 13:00–23:00
- commits on the same day are spread over those hours in order, so history never goes backwards and timestamps do not bunch up

## Examples

List the history of a clone:

```sh
python3 rewrite_history.py list --repo ~/Projects/worktrees/prorab-history
```

Replace an author and check the plan:

```sh
python3 rewrite_history.py authors replace "OLD_AUTHOR" "Jane Doe" "jane.doe@example.com"
python3 rewrite_history.py rewrite --start-date 2026-01-01 --repo ~/Projects/worktrees/prorab-history --dry-run
```

Rewrite the dates in place:

```sh
python3 rewrite_history.py rewrite --start-date 2026-01-01 --repo ~/Projects/worktrees/prorab-history
```

## Notes

- All times in `America/Los_Angeles` (PST).
- Tags are rewritten along with the commits.
- `Signed-off-by` lines of authors mapped in `authors.json` are removed from the commit messages. Other mentions of the old name are left as they are.
- After a successful rewrite the old history is permanently deleted from the repository: `refs/original/` backups, all reflogs and every unreachable object. There is no undo, so work on a clone or keep a backup.
- `rewrite` refuses to run while the repository has stashes, because the cleanup would destroy them.
- Re-running `rewrite` re-spreads the dates, so start from a clean clone.
