#!/usr/bin/env python3
"""Rewrite the commit dates of a repository so history spreads naturally
across [start-date, now] instead of one clump.

Subcommands:
  list                              list commits (index, date, author, subject)
  authors                           list authors with commit counts
  authors replace OLD NEW EMAIL     record an author mapping in authors.json
  rewrite --start-date YYYY-MM-DD   rewrite author+committer dates (and mapped authors)

Distribution model ("irregular linear"):
  - commits are spread from start-date midnight PST to now, oldest at the
    start and newest at now, but each commit's position is offset by a
    per-commit pseudo-random value (hash of its hash), so the spacing is
    irregular instead of a regular grid.
  - the time of day is sampled deterministically (hash of the commit hash):
    regular commits 8:00-23:00, merge commits 13:00-23:00.
  - dates are clamped to be monotonic so history never goes backwards.

Deterministic: the same start date and the same repo always produce the
same plan, except that "now" moves forward between runs.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo

TIMEZONE = "America/Los_Angeles"
REGULAR_HOURS = (8, 23)
MERGE_HOURS = (13, 23)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MAPPING_PATH = os.path.join(SCRIPT_DIR, "authors.json")


def git(repo, *args, input_text=None):
    return subprocess.check_output(
        ["git", "-C", repo, *args],
        text=True,
        input=input_text,
        encoding="utf-8",
        errors="replace",
    )


def load_commits(repo):
    # Cover the same refs as filter-branch --all, minus its own backups.
    # --date-order guarantees parents come before children despite clock skew.
    out = git(repo, "log", "--exclude=refs/original/*", "--all", "--date-order", "--reverse",
              "--format=%H%x00%an%x00%ae%x00%at%x00%s%x00%P")
    commits = []
    # not splitlines(): it also splits on \f, \x85, etc. inside subjects
    for line in out.split("\n"):
        parts = line.split("\x00")
        if len(parts) != 6:
            continue
        hash_, author_name, author_email, timestamp, subject, parents = parts
        parent_ids = parents.split() if parents else []
        commits.append({
            "hash": hash_,
            "author_name": author_name,
            "author_email": author_email,
            "timestamp": int(timestamp),
            "subject": subject,
            "parents": parent_ids,
            "merge": len(parent_ids) > 1,
        })
    return commits


def load_mapping():
    if not os.path.exists(MAPPING_PATH):
        return {}
    with open(MAPPING_PATH) as fh:
        return json.load(fh)


def save_mapping(mapping):
    with open(MAPPING_PATH, "w") as fh:
        json.dump(mapping, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def hash_frac(hash_, index):
    digest = hashlib.sha256(f"{hash_}:{index}".encode()).hexdigest()
    return int(digest[:8], 16) / 0x100000000


def build_plan(commits, start, now):
    """Return {hash: {"date": datetime, "author_name": str, "author_email": str}}."""
    n = len(commits)
    span = now - start
    mapping = load_mapping()
    plan = {}
    prev = start
    for i, commit in enumerate(commits):
        u = hash_frac(commit["hash"], 0)
        v = hash_frac(commit["hash"], 1)
        w = hash_frac(commit["hash"], 2)
        x = hash_frac(commit["hash"], 3)
        # irregular position: base slot + per-commit offset in [0, 1)
        pos = start + span * (i + u) / n
        pos = max(pos, prev)
        lo, hi = MERGE_HOURS if commit["merge"] else REGULAR_HOURS
        hour = lo + int(v * (hi - lo))
        minute = int(w * 60)
        second = int(x * 60)
        dt = pos.replace(hour=hour, minute=minute, second=second, microsecond=0)
        dt = max(dt, prev)
        dt = min(dt, now)
        prev = dt
        # author mapping (name and email, email is required for new authors)
        entry = mapping.get(commit["author_name"]) or {}
        new_name = entry.get("name", commit["author_name"])
        new_email = entry.get("email", commit["author_email"])
        plan[commit["hash"]] = {
            "date": dt,
            "author_name": new_name,
            "author_email": new_email,
        }
    return plan


def fmt_date(dt):
    return dt.strftime("%Y-%m-%d %H:%M %z")


def cmd_list(args):
    repo = args.repo or os.getcwd()
    commits = load_commits(repo)
    if not commits:
        print("No commits found.")
        return
    print(f"{len(commits)} commits, {commits[0]['subject']!r} ... {commits[-1]['subject']!r}")
    print()
    for i, c in enumerate(commits):
        dt = datetime.fromtimestamp(c["timestamp"], tz=ZoneInfo(TIMEZONE))
        merge = "merge" if c["merge"] else "     "
        print(f"{i:4}  {fmt_date(dt)}  {c['author_name']:<30} {merge} {c['subject']}")


def cmd_authors(args):
    if args.action == "replace":
        if not args.old or not args.new or not args.email:
            print("error: usage: authors replace OLD NEW EMAIL (email is required)", file=sys.stderr)
            sys.exit(2)
        mapping = load_mapping()
        mapping[args.old] = {"name": args.new, "email": args.email}
        save_mapping(mapping)
        print(f"Mapped {args.old!r} -> {args.new!r} <{args.email}>")
        return
    repo = args.repo or os.getcwd()
    commits = load_commits(repo)
    counts = {}
    for c in commits:
        key = (c["author_name"], c["author_email"])
        counts[key] = counts.get(key, 0) + 1
    mapping = load_mapping()
    print("Authors (commits):")
    for (name, email), count in sorted(counts.items(), key=lambda kv: -kv[1]):
        mapped = mapping.get(name)
        suffix = f"  -> {mapped.get('name')} <{mapped.get('email')}>" if mapped else ""
        print(f"  {count:4}  {name:<30} <{email}>{suffix}")


def cmd_rewrite(args):
    repo = args.repo or os.getcwd()
    commits = load_commits(repo)
    if not commits:
        print("No commits found.")
        return
    tz = ZoneInfo(TIMEZONE)
    start = datetime.strptime(args.start_date, "%Y-%m-%d").replace(tzinfo=tz)
    now = datetime.now(tz)
    if start >= now:
        print("error: start date must be before now", file=sys.stderr)
        sys.exit(2)
    plan = build_plan(commits, start, now)
    if args.dry_run:
        print(f"Plan for {len(commits)} commits, {fmt_date(start)} .. {fmt_date(now)}:")
        print()
        for i, c in enumerate(commits):
            p = plan[c["hash"]]
            print(f"{i:4}  {fmt_date(p['date'])}  {p['author_name']:<30} {c['subject']}")
        print()
        print("Dry run - nothing was rewritten.")
        return
    # write plan to a temp file and rewrite via git filter-branch
    plan_json = {
        h: {
            "date": p["date"].strftime("%Y-%m-%dT%H:%M:%S%z"),
            "author_name": p["author_name"],
            "author_email": p["author_email"],
        }
        for h, p in plan.items()
    }
    fd, plan_path = tempfile.mkstemp(prefix="rewrite-plan-", suffix=".json")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(plan_json, fh)
        env = os.environ.copy()
        env["REWRITE_PLAN"] = plan_path
        env["REWRITE_FILTER"] = os.path.join(SCRIPT_DIR, "commit_filter.py")
        subprocess.check_call(
            ["git", "-C", repo, "filter-branch", "--force",
             "--env-filter", 'exports=$(python3 "$REWRITE_FILTER") && eval "$exports" || exit 1',
             "--tag-name-filter", "cat",
             "--", "--all"],
            env=env,
        )
    finally:
        os.unlink(plan_path)
    print(f"Rewrote {len(plan)} commits in {repo}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list commits")
    p_list.add_argument("--repo", help="repository path (default: current directory)")
    p_list.set_defaults(func=cmd_list)

    p_authors = sub.add_parser("authors", help="list authors, or 'authors replace OLD NEW EMAIL'")
    p_authors.add_argument("--repo", help="repository path (default: current directory)")
    p_authors.add_argument("action", nargs="?", choices=["replace"], help="'replace' to replace an author")
    p_authors.add_argument("old", nargs="?")
    p_authors.add_argument("new", nargs="?")
    p_authors.add_argument("email", nargs="?", help="email of the new author (required for replace)")
    p_authors.set_defaults(func=cmd_authors)

    p_rewrite = sub.add_parser("rewrite", help="rewrite commit dates")
    p_rewrite.add_argument("--start-date", required=True, help="start date YYYY-MM-DD")
    p_rewrite.add_argument("--repo", help="repository path (default: current directory)")
    p_rewrite.add_argument("--dry-run", action="store_true", help="print the plan without rewriting")
    p_rewrite.set_defaults(func=cmd_rewrite)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
