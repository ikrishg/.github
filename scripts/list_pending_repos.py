#!/usr/bin/env python3
"""List in-scope GitHub repos that still need a Krish email rewrite on branches/tags."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# Reuse rewrite helpers from sibling module.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rewrite_one_repo import (  # noqa: E402
    needs_rewrite,
    target_identity,
    tmp_root,
)

SCOPE_OWNERS = ("ikrishg", "FreyHacks", "withciel")
SKIP_REPOS = frozenset(
    {
        "FreyHacks/mlh-hackathon-organizer-guide",  # no Krish commits
    }
)


def gh_json(cmd: list[str]) -> list[dict]:
    p = subprocess.run(cmd, text=True, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout)[-500:])
    data = json.loads(p.stdout or "[]")
    if isinstance(data, dict) and "repositories" in data:
        return data["repositories"]
    if isinstance(data, list):
        return data
    return []


def list_in_scope() -> list[str]:
    names: set[str] = set()
    for owner in SCOPE_OWNERS:
        p = subprocess.run(
            ["gh", "repo", "list", owner, "--limit", "200", "--json", "name,owner,isArchived"],
            text=True,
            capture_output=True,
        )
        if p.returncode != 0:
            print(f"warn: gh repo list {owner}: {(p.stderr or p.stdout)[-200:]}", file=sys.stderr)
            continue
        for row in json.loads(p.stdout):
            full = f"{row['owner']['login']}/{row['name']}"
            names.add(full)
    # Repos you can push but that live only under user listing.
    p = subprocess.run(
        [
            "gh",
            "api",
            "user/repos",
            "--paginate",
            "-q",
            '.[] | select(.permissions.push == true) | .full_name',
        ],
        text=True,
        capture_output=True,
    )
    if p.returncode == 0:
        for line in p.stdout.splitlines():
            owner = line.split("/")[0]
            if owner in SCOPE_OWNERS:
                names.add(line.strip())
    return sorted(names)


def main() -> int:
    only_pending = "--pending-only" in sys.argv
    names = list_in_scope()
    pending: list[str] = []
    root = tmp_root()
    root.mkdir(parents=True, exist_ok=True)

    for full_name in names:
        if full_name in SKIP_REPOS:
            continue
        _, target_email = target_identity(full_name)
        mirror = root / "scan" / (full_name.replace("/", "__") + ".git")
        mirror.parent.mkdir(parents=True, exist_ok=True)
        if mirror.exists():
            subprocess.run(["rm", "-rf", str(mirror)], check=False)
        cp = subprocess.run(
            ["git", "clone", "--mirror", f"https://github.com/{full_name}.git", str(mirror)],
            capture_output=True,
            text=True,
        )
        if cp.returncode != 0:
            print(f"# SKIP {full_name} (clone failed)", file=sys.stderr)
            subprocess.run(["rm", "-rf", str(mirror)], check=False)
            continue
        stats = needs_rewrite(str(mirror), target_email)
        subprocess.run(["rm", "-rf", str(mirror)], check=False)
        if stats["identity_changes"] or stats["coauthor_lines_to_fix"]:
            pending.append(full_name)
            print(
                f"{full_name}\tidentity={stats['identity_changes']}\tcoauthor={stats['coauthor_lines_to_fix']}",
                file=sys.stderr,
            )

    if only_pending:
        for n in pending:
            print(n)
    else:
        print(json.dumps({"in_scope": names, "pending": pending}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())