#!/bin/sh
# One line per open issue: number, title, labels, open blockers, and the PRs
# and default-branch commits that mention it. Read this, then judge each issue.
# Usage: issue-status.sh [repo owner/name]
set -eu
repo=${1:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}
base=$(gh repo view "$repo" --json defaultBranchRef -q .defaultBranchRef.name)
git fetch -q origin "$base" 2>/dev/null || true
gh issue list --repo "$repo" --state open --limit 500 \
  --json number,title,labels,closedByPullRequestsReferences \
  --jq '.[] | [.number, .title, ([.labels[].name] | join(",")), ([.closedByPullRequestsReferences[] | "#\(.number)"] | join(" "))] | @tsv' |
while IFS="$(printf '\t')" read -r n title labels linked; do
  blockers=$(gh api "repos/$repo/issues/$n" --jq '.issue_dependencies_summary.blocked_by // 0' 2>/dev/null || echo "?")
  merged=$(gh pr list --repo "$repo" --state merged --search "#$n" --limit 5 \
    --json number --jq '[.[] | "#\(.number)"] | join(" ")' 2>/dev/null || true)
  commits=$(git log "origin/$base" --format=%h --grep="#$n\b" -E 2>/dev/null | head -5 | tr '\n' ' ')
  printf '#%s\t%s\t[%s]\tblockers=%s\tlinked-prs=%s\tmerged-prs-mentioning=%s\tcommits=%s\n' \
    "$n" "$title" "$labels" "$blockers" "${linked:--}" "${merged:--}" "${commits:--}"
done
