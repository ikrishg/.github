# Krish email history rewrite (local runner)

Scripts to mirror-clone **pending** repositories under `/tmp`, rewrite Krish Gupta author/committer metadata and `Co-authored-by` trailers with `git filter-repo`, force-push **branches and tags**, then **delete** the temporary clones.

## Prerequisites

```bash
gh auth login
gh auth setup-git
pip install git-filter-repo   # or your OS package manager
```

## Quick start

From a clone of `ikrishg/.github`:

```bash
chmod +x scripts/rewrite-pending-repos.sh scripts/rewrite_one_repo.py scripts/list_pending_repos.py

# See what still needs work (scans via mirror clones under /tmp, then removes scan dirs)
./scripts/rewrite-pending-repos.sh --dry-run

# Rewrite + force-push every pending repo (ikrishg, FreyHacks, withciel)
./scripts/rewrite-pending-repos.sh
```

## Options

| Flag | Meaning |
|------|---------|
| `--dry-run` | List pending repos only (no filter-repo, no push) |
| `--no-push` | Rewrite mirrors under `/tmp` but do not push |
| `--try-pull-refs` | Also try `refs/pull/*` (GitHub almost always rejects: *hidden ref*) |
| `--no-unarchive` | Do not temporarily unarchive archived repos |
| `--repos a/b,c/d` | Process only these names (skip auto-detect) |

## Temp directories

- Default root: `/tmp/krish-email-rewrite`
- Mirror clones: `/tmp/krish-email-rewrite/mirrors/` — **removed after each repo**
- Scan clones: `/tmp/krish-email-rewrite/scan/` — removed after scan / at end
- JSON logs: `/tmp/krish-email-rewrite/reports/` — kept for your review

Override root: `KRISH_REWRITE_TMP=/tmp/my-run ./scripts/rewrite-pending-repos.sh`

## Canonical email per repo

| Repository | Krish email |
|------------|-------------|
| `withciel/*` | `krish@withciel.com` |
| `ikrishg/cu` | `krish.gupta@bsccsh.christuniversity.in` |
| `ikrishg/kisht` (Dolfin) | `krish@whiffling.com` |
| Everything else in scope | `135469703+ikrishg@users.noreply.github.com` |

## Single repository

```bash
export KRISH_REWRITE_TMP=/tmp/krish-email-rewrite
python3 scripts/rewrite_one_repo.py ikrishg/dotfiles --clone --push
rm -rf "$KRISH_REWRITE_TMP/mirrors/ikrishg__dotfiles.git"
```

## Rulesets on `main`

Many `ikrishg` repos block direct `main` force-pushes (PR + linear history). The script will still push other branches/tags that succeed. For `main`, temporarily **disable** or add yourself as **bypass** on the repository ruleset, re-run for that repo with:

```bash
./scripts/rewrite-pending-repos.sh --repos ikrishg/cu
```

For `ikrishg/cu`, you can also promote an already-rewritten branch:

```bash
git push --force origin cursor/krish-email-history-rewrite-e20d:main
```

(only after ruleset allows it.)