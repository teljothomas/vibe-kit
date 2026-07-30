#!/usr/bin/env bash
#
# One-shot GitHub configuration for publishing this repo. Run it yourself — it is not run
# by any hook, workflow, or agent, and nothing in vibe calls it.
#
# It is the only file in this repo that touches the network, which is why it is a shell
# script you read before running rather than a `vibe` subcommand: invariant 1 says vibe makes
# no network calls, and that invariant does not get an exception for convenience.
#
#   ./scripts/repo-setup.sh            # show what it would do, change nothing
#   ./scripts/repo-setup.sh --apply    # actually do it
#
# Requires: gh (authenticated with repo + admin:repo_hook scope), git.
# Idempotent: every step is safe to re-run.

set -euo pipefail

OWNER="teljothomas"
REPO="vibe-kit"
SLUG="${OWNER}/${REPO}"
TAG="v2.2.0"
DEFAULT_BRANCH="main"
REQUIRED_CHECK="gate"   # the job id in .github/workflows/vibe.yml

TOPICS=(
  ai-agents
  claude-code
  agentic-coding
  llm-tooling
  spec-driven-development
  cursor
  aider
  developer-tools
)

APPLY=0
[ "${1:-}" = "--apply" ] && APPLY=1

run() {
  if [ "$APPLY" -eq 1 ]; then
    echo "+ $*"
    "$@"
  else
    echo "  would run: $*"
  fi
}

command -v gh >/dev/null || { echo "gh not found: https://cli.github.com" >&2; exit 3; }
gh auth status >/dev/null 2>&1 || { echo "gh is not authenticated — run: gh auth login" >&2; exit 3; }

if [ "$APPLY" -eq 0 ]; then
  echo "DRY RUN — nothing will change. Re-run with --apply."
  echo
fi

# ---------------------------------------------------------------------------
# 0. The repo itself
# ---------------------------------------------------------------------------
# Both CI workflows trigger on `push: branches: [main]`, and branch protection below
# targets main. A repo still on master gets neither.
#
# Renaming master while checked out somewhere else is how you publish the wrong tree: the
# rename moves whatever master points at, which need not be the work you are releasing, and
# every later step (push, tag, release notes, protection) then targets that. So the only
# branch this will rename is one you are standing on.
current_branch="$(git rev-parse --abbrev-ref HEAD)"
if [ "$current_branch" != "$DEFAULT_BRANCH" ]; then
  if [ "$current_branch" = "master" ]; then
    echo "note: local default branch is 'master'; workflows and protection target '$DEFAULT_BRANCH'"
    run git branch -M master "$DEFAULT_BRANCH"
  else
    echo "refusing: on branch '$current_branch', not '$DEFAULT_BRANCH'." >&2
    echo "This script publishes '$DEFAULT_BRANCH' and tags ${TAG}. Check out the branch you" >&2
    echo "intend to release first, e.g.:" >&2
    echo "    git checkout master && git merge --ff-only $current_branch && git branch -M $DEFAULT_BRANCH" >&2
    exit 3
  fi
fi

if gh repo view "$SLUG" >/dev/null 2>&1; then
  echo "repo $SLUG exists"
else
  # --source=. adds the remote and pushes. Public: this is an MIT release.
  run gh repo create "$SLUG" --public --source=. --remote=origin --push \
    --description "A build protocol for AI coding agents, and the stdlib-only CLI that enforces it."
fi

# ---------------------------------------------------------------------------
# 1. Metadata and discovery
# ---------------------------------------------------------------------------
run gh repo edit "$SLUG" \
  --description "A build protocol for AI coding agents, and the stdlib-only CLI that enforces it." \
  --homepage "https://github.com/${SLUG}" \
  --add-topic "$(IFS=,; echo "${TOPICS[*]}")" \
  --enable-discussions \
  --enable-issues \
  --enable-wiki=false \
  --enable-projects=false \
  --delete-branch-on-merge

# ---------------------------------------------------------------------------
# 2. Tag and push — must happen before branch protection (step 3), because
#    the protection API 404s until the branch exists on GitHub.
# ---------------------------------------------------------------------------
if git rev-parse -q --verify "refs/tags/${TAG}" >/dev/null; then
  echo "tag ${TAG} exists locally"
else
  run git tag -a "$TAG" -m "vibe-kit ${TAG}"
fi
run git push origin "$DEFAULT_BRANCH" --tags

# ---------------------------------------------------------------------------
# 3. Branch protection — the only tier that is not locally bypassable
# ---------------------------------------------------------------------------
# Tier 1 (guard hook) and tier 2 (git hooks) are both bypassable by design: VIBE_GUARD=off
# and --no-verify. CI is the backstop, and CI is only as unbypassable as this rule. Without
# it, .github/workflows/vibe.yml is advisory and the third tier does not exist.
if [ "$APPLY" -eq 1 ]; then
  gh api -X PUT "repos/${SLUG}/branches/${DEFAULT_BRANCH}/protection" \
    -H "Accept: application/vnd.github+json" \
    --input - <<JSON
{
  "required_status_checks": { "strict": true, "contexts": ["${REQUIRED_CHECK}"] },
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
else
  echo "  would run: gh api -X PUT repos/${SLUG}/branches/${DEFAULT_BRANCH}/protection"
  echo "             (require status check '${REQUIRED_CHECK}', block force-push and deletion)"
fi

# ---------------------------------------------------------------------------
# 4. Private vulnerability reporting — SECURITY.md points at it
# ---------------------------------------------------------------------------
run gh api -X PUT "repos/${SLUG}/private-vulnerability-reporting"

# ---------------------------------------------------------------------------
# 5. Release
# ---------------------------------------------------------------------------
# Draft, not published: read the generated notes against CHANGELOG.md before it goes live.
# --notes-start-tag is deliberately omitted: v2.0.0 and v2.1.0 were never tagged (they were
# phase completions, not git tags), so v2.2.0 is the first tag in the repo and generated notes
# should cover the whole history. Add it once a previous tag exists.
run gh release create "$TAG" \
  --draft \
  --title "vibe-kit ${TAG}" \
  --generate-notes

echo
if [ "$APPLY" -eq 1 ]; then
  echo "Done. The release is a DRAFT — review it, then publish:"
  echo "  gh release edit ${TAG} --draft=false"
else
  echo "Dry run complete. Re-run with --apply to make these changes."
fi
