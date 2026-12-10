#!/usr/bin/env python3
"""Rewrite one bare git repo: mailmap, Co-authored-by, optional force-push."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

OLD_EMAILS = [
    "135469703+kkrishguptaa@users.noreply.github.com",
    "kkrishguptaa@users.noreply.github.com",
    "ikrishg@users.noreply.github.com",
    "xkrishguptaa@users.noreply.github.com",
    "krish@krishg.com",
    "hi@xkrish.co",
    "krshkun@proton.me",
    "m.krishggupta@icloud.com",
    "m.krishggupta@gmail.com",
    "m.krishguptaa@gmail.com",
    "xkrishguptaa@gmail.com",
    "xkrishguptaa@Krishs-MacBook-Air.local",
    "krshg@outlook.com",
    "krishguptadev@outlook.com",
    "krishstwt@gmail.com",
    "krshkodes@gmail.com",
    "krishdevdb@gmail.com",
    "krishdevdb@users.noreply.github.com",
    "76587897+krishdevdb@users.noreply.github.com",
    "135469703+ikrishg@users.noreply.github.com",
]

GITHUB_COMMITTER = "noreply@github.com"
DEFAULT_TMP = "/tmp/krish-email-rewrite"


def tmp_root() -> Path:
    return Path(os.environ.get("KRISH_REWRITE_TMP", DEFAULT_TMP))


def git_env() -> dict[str, str]:
    env = os.environ.copy()
    # On your machine: run `gh auth setup-git` once; optional override.
    helper = os.environ.get("KRISH_GIT_CREDENTIAL_HELPER", "")
    if helper:
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "credential.helper"
        env["GIT_CONFIG_VALUE_0"] = helper
    return env


def target_identity(full_name: str) -> tuple[str, str]:
    if full_name.startswith("withciel/"):
        return "Krish Gupta", "krish@withciel.com"
    if full_name == "ikrishg/cu":
        return "Krish Gupta", "krish.gupta@bsccsh.christuniversity.in"
    if full_name == "ikrishg/kisht":
        return "Krish Gupta", "krish@whiffling.com"
    return "Krish Gupta", "135469703+ikrishg@users.noreply.github.com"


def run(
    cmd: list[str], *, cwd: str | None = None, check: bool = True, env: dict | None = None
) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, env=env or git_env())
    if check and p.returncode != 0:
        raise RuntimeError(
            f"cmd failed ({p.returncode}): {' '.join(cmd)}\n{(p.stderr or p.stdout)[-2000:]}"
        )
    return p


def git(cwd: str, *args: str, check: bool = True) -> str:
    return run(["git", "-C", cwd, *args], check=check).stdout


def write_mailmap(path: Path, target_email: str) -> None:
    lines = [
        "# Map Krish Gupta's historical identities to this repository's canonical email.",
        f"Krish Gupta <{target_email}> <{target_email}>",
    ]
    seen = {target_email.lower()}
    for old in OLD_EMAILS:
        ol = old.lower()
        if ol in seen:
            continue
        seen.add(ol)
        lines.append(f"Krish Gupta <{target_email}> <{old}>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_replace_message(path: Path, target_name: str, target_email: str) -> None:
    lines: list[str] = []
    replacement = f"Co-authored-by: {target_name} <{target_email}>"
    for old in OLD_EMAILS:
        esc = re.escape(old)
        lines.append(f"regex:(?im)^Co-authored-by:\\s*[^<\\n]*<{esc}>\\s*$==>{replacement}")
        lines.append(f"literal:Co-authored-by: {target_name} <{old}>==>{replacement}")
        lines.append(f"literal:Co-authored-by: Krish Gupta <{old}>==>{replacement}")
        lines.append(f"literal:Co-authored-by: krish <{old}>==>{replacement}")
        lines.append(f"literal:Co-authored-by: ikrishg <{old}>==>{replacement}")
    lines.append(
        "regex:(?im)^Co-authored-by:\\s*[^<\\n]*<ikrishg@users\\.noreply\\.github\\.com>\\s*$==>"
        + replacement
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def branch_tag_refs(repo: str) -> list[str]:
    out = git(repo, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags", check=False)
    return [r for r in out.splitlines() if r.strip()]


def needs_rewrite(repo: str, target_email: str) -> dict:
    """Scan branch/tag history only (not refs/pull/*)."""
    old_lower = {e.lower() for e in OLD_EMAILS}
    target_l = target_email.lower()
    refs = branch_tag_refs(repo)
    if not refs:
        return {"identity_changes": 0, "coauthor_lines_to_fix": 0, "commits": 0}

    log = run(
        ["git", "-C", repo, "log", "--format=%H%x09%an%x09%ae%x09%cn%x09%ce", *refs],
        check=False,
    ).stdout
    ident = 0
    seen: set[str] = set()
    for line in log.splitlines():
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        h, an, ae, cn, ce = parts
        if h in seen:
            continue
        seen.add(h)
        a_old = ae.lower() in old_lower and ae.lower() != target_l
        c_old = ce.lower() in old_lower and ce.lower() != target_l
        a_name = ae.lower() == target_l and an != "Krish Gupta"
        c_name = ce.lower() == target_l and cn != "Krish Gupta"
        if a_old or c_old or a_name or c_name:
            ident += 1

    bodies = run(
        ["git", "-C", repo, "log", "--format=%B", *refs],
        check=False,
    ).stdout
    coauthor_hits = 0
    for line in bodies.splitlines():
        if not line.lower().startswith("co-authored-by:"):
            continue
        low = line.lower()
        if target_l in low:
            continue
        if any(o in low for o in old_lower):
            if "krish" in low or "ikrish" in low or "kkrish" in low:
                coauthor_hits += 1
        elif "ikrishg@users.noreply.github.com" in low or "kkrishguptaa" in low:
            coauthor_hits += 1

    return {
        "commits": len(seen),
        "identity_changes": ident,
        "coauthor_lines_to_fix": coauthor_hits,
    }


def push_refs(repo: str, remote_url: str, *, include_pull: bool) -> list[dict]:
    run(["git", "-C", repo, "remote", "remove", "origin"], check=False)
    run(["git", "-C", repo, "remote", "add", "origin", remote_url])
    run(["git", "-C", repo, "config", "--bool", "remote.origin.mirror", "false"])
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs").splitlines()
    refs = [r for r in refs if r and not r.startswith("refs/remotes/")]
    if not include_pull:
        refs = [r for r in refs if not r.startswith("refs/pull/")]
    results = []
    for ref in sorted(refs):
        p = run(
            ["git", "-C", repo, "push", "--force", "origin", f"{ref}:{ref}"],
            check=False,
        )
        ok = p.returncode == 0
        results.append({"ref": ref, "ok": ok, "output": (p.stderr or p.stdout)[-800:]})
    return results


def verify_branches(full_name: str, target_email: str) -> dict:
    old_lower = {e.lower() for e in OLD_EMAILS}
    target_l = target_email.lower()
    with tempfile.TemporaryDirectory(prefix="krish-verify-", dir="/tmp") as td:
        dest = os.path.join(td, "repo.git")
        p = run(
            ["git", "clone", "--mirror", f"https://github.com/{full_name}.git", dest],
            check=False,
        )
        if p.returncode != 0:
            return {"clone_ok": False, "error": (p.stderr or p.stdout)[-500:]}
        refs = branch_tag_refs(dest)
        if not refs:
            return {"clone_ok": True, "stale_author_emails": [], "bad_coauthor_count": 0}
        emails = sorted(
            set(
                run(["git", "-C", dest, "log", "--format=%ae %ce", *refs], check=False)
                .stdout.split()
            )
        )
        stale = [e for e in emails if e.lower() in old_lower and e.lower() != target_l]
        bodies = run(["git", "-C", dest, "log", "--format=%B", *refs], check=False).stdout
        bad_co = 0
        for line in bodies.splitlines():
            if not line.lower().startswith("co-authored-by:"):
                continue
            low = line.lower()
            if target_l in low:
                continue
            if any(o in low for o in old_lower) and (
                "krish" in low or "ikrish" in low or "kkrish" in low
            ):
                bad_co += 1
            elif "ikrishg@users.noreply.github.com" in low or "kkrishguptaa" in low:
                bad_co += 1
        return {"clone_ok": True, "stale_author_emails": stale, "bad_coauthor_count": bad_co}


def main() -> int:
    ap = argparse.ArgumentParser(description="Rewrite Krish Gupta emails in one bare repository.")
    ap.add_argument("full_name", help="owner/repo")
    ap.add_argument("--repo-path", help="bare mirror path (under /tmp by default)")
    ap.add_argument("--clone", action="store_true", help="fresh mirror clone into --repo-path")
    ap.add_argument("--push", action="store_true", help="force-push heads/tags after rewrite")
    ap.add_argument(
        "--try-pull-refs",
        action="store_true",
        help="also attempt refs/pull/* (GitHub usually rejects as hidden refs)",
    )
    ap.add_argument("--skip-filter", action="store_true")
    ap.add_argument("--check-only", action="store_true", help="only report whether rewrite is needed")
    args = ap.parse_args()

    full_name = args.full_name
    target_name, target_email = target_identity(full_name)
    root = tmp_root()
    root.mkdir(parents=True, exist_ok=True)

    if args.repo_path:
        repo = args.repo_path
    else:
        repo = str(root / "mirrors" / f"{full_name.replace('/', '__')}.git")

    if args.clone or not os.path.isdir(os.path.join(repo, "objects")):
        run(["rm", "-rf", repo], check=False)
        os.makedirs(os.path.dirname(repo), exist_ok=True)
        p = run(
            ["git", "clone", "--mirror", f"https://github.com/{full_name}.git", repo],
            check=False,
        )
        if p.returncode != 0:
            print(
                json.dumps(
                    {
                        "full_name": full_name,
                        "action": "clone_failed",
                        "error": (p.stderr or p.stdout)[-800:],
                    },
                    indent=2,
                )
            )
            return 1

    before = needs_rewrite(repo, target_email)
    report: dict = {
        "full_name": full_name,
        "target": f"{target_name} <{target_email}>",
        "before": before,
    }

    if args.check_only:
        report["action"] = "needs_rewrite" if (
            before["identity_changes"] or before["coauthor_lines_to_fix"]
        ) else "clean"
        print(json.dumps(report, indent=2))
        return 0

    if (
        before["identity_changes"] > 0 or before["coauthor_lines_to_fix"] > 0
    ) and not args.skip_filter:
        mailmap = root / "mailmaps" / (full_name.replace("/", "__") + ".mailmap")
        repl = root / "replace-msg" / (full_name.replace("/", "__") + ".txt")
        mailmap.parent.mkdir(parents=True, exist_ok=True)
        repl.parent.mkdir(parents=True, exist_ok=True)
        write_mailmap(mailmap, target_email)
        write_replace_message(repl, target_name, target_email)
        before_hashes = set(git(repo, "rev-list", "--all").split())
        p = run(
            [
                "git",
                "-C",
                repo,
                "filter-repo",
                "--mailmap",
                str(mailmap),
                "--replace-message",
                str(repl),
                "--replace-refs",
                "delete-no-add",
                "--force",
            ],
            check=False,
        )
        if p.returncode != 0:
            report["action"] = "filter_failed"
            report["error"] = (p.stderr or p.stdout)[-1500:]
            print(json.dumps(report, indent=2))
            return 1
        after_hashes = set(git(repo, "rev-list", "--all").split())
        report["hashes_replaced"] = len(before_hashes - after_hashes)
        report["after"] = needs_rewrite(repo, target_email)
    else:
        report["action"] = "skip_filter"
        report["after"] = before

    if args.push:
        pushes = push_refs(
            repo,
            f"https://github.com/{full_name}.git",
            include_pull=args.try_pull_refs,
        )
        report["pushes"] = pushes
        report["push_ok"] = sum(1 for x in pushes if x["ok"])
        report["push_fail"] = sum(1 for x in pushes if not x["ok"])
        report["verify"] = verify_branches(full_name, target_email)
        report["action"] = "pushed" if report["push_fail"] == 0 else "partial_push"

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())