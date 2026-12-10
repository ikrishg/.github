#!/usr/bin/env bash
# Clone pending in-scope repos under /tmp, rewrite Krish author/committer + Co-authored-by,
# force-push branches/tags, then delete each mirror clone.
#
# Prerequisites on your machine:
#   brew install gh git git-filter-repo   # or apt/pip equivalent
#   gh auth login
#   gh auth setup-git
#
# Usage:
#   ./scripts/rewrite-pending-repos.sh              # auto-detect pending, rewrite, push
#   ./scripts/rewrite-pending-repos.sh --dry-run    # list pending only (still clones for scan)
#   ./scripts/rewrite-pending-repos.sh --no-push    # rewrite locally, no force-push
#   ./scripts/rewrite-pending-repos.sh --repos ikrishg/cu,ikrishg/dotfiles
#
# Environment:
#   KRISH_REWRITE_TMP=/tmp/krish-email-rewrite   # all temp data (removed when done)
#   KRISH_GIT_CREDENTIAL_HELPER='!gh auth git-credential'  # optional; default: git uses gh setup-git

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TMP_ROOT="${KRISH_REWRITE_TMP:-/tmp/krish-email-rewrite}"
PY="${SCRIPT_DIR}/rewrite_one_repo.py"
LIST_PY="${SCRIPT_DIR}/list_pending_repos.py"

DRY_RUN=0
NO_PUSH=0
TRY_PULL=0
REPOS_CSV=""
UNARCHIVE=1

usage() {
  sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --dry-run) DRY_RUN=1 ;;
    --no-push) NO_PUSH=1 ;;
    --try-pull-refs) TRY_PULL=1 ;;
    --no-unarchive) UNARCHIVE=0 ;;
    --repos=*) REPOS_CSV="${1#--repos=}"; shift ;;
    --repos)
      shift
      REPOS_CSV="${1:-}"
      shift
      ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

require() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

require gh
require git
require python3
require git-filter-repo

gh auth status >/dev/null 2>&1 || {
  echo "Run: gh auth login" >&2
  exit 1
}

mkdir -p "$TMP_ROOT/reports"
REPORT="$TMP_ROOT/reports/run-$(date -u +%Y%m%dT%H%M%SZ).log"
exec > >(tee -a "$REPORT") 2>&1

echo "=== Krish email history rewrite ==="
echo "Temp root: $TMP_ROOT"
echo "Log: $REPORT"

mapfile -t REPOS < <(
  if [[ -n "$REPOS_CSV" ]]; then
    tr ',' '\n' <<<"$REPOS_CSV"
  else
    python3 "$LIST_PY" --pending-only
  fi
)

if [[ ${#REPOS[@]} -eq 0 ]]; then
  echo "No pending repositories found."
  rm -rf "$TMP_ROOT/scan" "$TMP_ROOT/mirrors"
  exit 0
fi

echo "Repositories to process (${#REPOS[@]}):"
printf '  - %s\n' "${REPOS[@]}"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "Dry run: exiting before rewrite/push."
  exit 0
fi

failures=0
for full_name in "${REPOS[@]}"; do
  [[ -z "$full_name" ]] && continue
  safe="${full_name//\//__}"
  mirror="$TMP_ROOT/mirrors/${safe}.git"
  archived_was=0

  echo ""
  echo "======== $full_name ========"

  if [[ "$UNARCHIVE" -eq 1 ]]; then
    if gh api "repos/$full_name" --jq .archived 2>/dev/null | grep -q true; then
      echo "Unarchiving $full_name ..."
      gh api -X PATCH "repos/$full_name" -f archived=false >/dev/null
      archived_was=1
    fi
  fi

  mkdir -p "$TMP_ROOT/mirrors"
  rm -rf "$mirror"

  push_args=(python3 "$PY" "$full_name" --clone --repo-path "$mirror")
  if [[ "$NO_PUSH" -eq 0 ]]; then
    push_args+=(--push)
  fi
  if [[ "$TRY_PULL" -eq 1 ]]; then
    push_args+=(--try-pull-refs)
  fi

  set +e
  "${push_args[@]}" | tee "$TMP_ROOT/reports/${safe}.json"
  rc=${PIPESTATUS[0]}
  set -e

  if [[ "$archived_was" -eq 1 ]]; then
    echo "Re-archiving $full_name ..."
    gh api -X PATCH "repos/$full_name" -f archived=true >/dev/null || true
  fi

  echo "Removing clone $mirror"
  rm -rf "$mirror"

  if [[ "$rc" -ne 0 ]]; then
    echo "FAILED: $full_name (exit $rc)"
  failures=$((failures + 1))
  fi
done

rm -rf "$TMP_ROOT/scan" "$TMP_ROOT/mailmaps" "$TMP_ROOT/replace-msg" 2>/dev/null || true

echo ""
if [[ "$failures" -gt 0 ]]; then
  echo "$failures repository run(s) failed. See $TMP_ROOT/reports/"
  echo "Common causes: Default Branch ruleset blocks main (disable/bypass temporarily),"
  echo "or missing push permission on a private/org repo."
  exit 1
fi

echo "All done. Reports kept in $TMP_ROOT/reports/ (mirror clones removed)."
exit 0