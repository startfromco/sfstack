---
name: repo-cleanup
description: Audit a GitHub repo's branches, worktrees, open pull requests and open issues, then clean up what is done or dead, after the user approves a plan. Finds branches merged by merge, squash or rebase, branches of closed or abandoned PRs, local branches whose remote is gone, prunable worktrees, open PRs whose changes already landed or that went stale, and open issues that a merged PR or commit already fixed or that went stale. Deletes and closes with a comment that gives the evidence. Use whenever the user asks to clean up, tidy, prune or triage a repo, delete merged/stale/old branches, close issues that should be closed, close stale or abandoned PRs, do repo housekeeping or hygiene, or "go through the issues and PRs and close what's done", even if they name only one of branches, PRs or issues.
---

# Repo cleanup

The user wants the repo back to a state where every open branch, PR and issue still means something. The risk is the opposite mistake: deleting someone's unmerged work or closing an issue that is not fixed. So this skill always runs in two phases: **audit and plan** (read-only), then **apply only what the user approved**.

## 1. Check the target

- `gh repo view --json nameWithOwner,isFork,viewerPermission` and `git remote -v`. In a fork, `gh` can default to upstream while `origin` is the fork; confirm which repo the user means, then find the remote that points at it. From here on, pass that repo as `-R <owner/repo>` to every `gh` command and push to that remote, so the audit and the changes hit the same repo. Without write permission, report only.
- Read the repo's own rules if they exist and follow them over this skill: `CONTRIBUTING.md`, `docs/agents/issue-tracker.md`, `docs/agents/triage-labels.md`. They may say which branches are long-lived (`release/*`, `develop`), how issues get closed, or which label marks "won't fix".
- Ask the stale threshold only if the user hinted at one; otherwise use 60 days and say so in the plan.

## 2. Audit

Run `scripts/audit.py --repo <owner/repo> --remote <remote>` from inside the clone (add `--stale-days N` if needed). It fetches with `--prune` and changes nothing else. It stops if any fetch or push URL of the remote is not on the host `gh` queries (github.com or your Enterprise host; ssh host aliases are resolved) or does not point at the repo (a renamed repo's old URL is fine), and warns if the PR history was too long to load in full. It prints a table per section, each row with a suggested **bucket** and its **evidence**:

- Remote branches, local branches, worktrees, open PRs, open issues.
- Buckets: `delete: …` / `close: …` (strong evidence, recommend it), `ask…` (judgment call, needs the user), `keep`. An issue someone reopened after its fix merged, or one with an open PR still linked, is `ask`, never `close`; so is one whose reopen history could not be read.
- It detects squash and rebase merges: a branch whose combined diff is already in the default branch counts as merged even though `git branch --merged` misses it. If the default branch changed those lines later, the row is `ask` ("edited or reverted?"), because git cannot tell the two apart. Check `git log -p <base> -- <files the branch touched>`: later work on top means it is merged and safe to recommend; a revert or removal means the branch may be the only easy way to land it again, so say that. With git older than 2.38 the audit cannot check this at all: it warns, and every squash or rebase merge is `ask`.

The script is a first pass. Check every non-`keep` row before you put it in the plan:

- **Branches** – A `delete: merged` row is safe. For `ask` rows, look at what the branch holds (`git log --oneline <remote>/<default>..<remote>/<b>`, `git diff --stat <remote>/<default>...<remote>/<b>`) and say in one line what would be lost. Never put a long-lived branch (`main`, `master`, `develop`, `release/*`, `gh-pages`, anything protected or named in the repo docs) in the delete list.
- **PRs** – For `ask` rows read the PR (`gh pr view <n> --comments`): a stale PR with a recent "still working on this" comment is not abandoned. A PR whose issue another PR fixed is superseded; name the one that won.
- **Issues** – A merged PR whose closing keyword names the issue (`close: fixed`) is strong evidence, but read the issue: if it lists several things and the PR did one, it is not fixed. An `ask: maybe fixed` row is only a mention: read the PR or commit diff against the issue before you call it fixed. For `ask: stale` rows read the thread: closed as stale is right for an unanswered question or an unreproducible bug, wrong for an accepted feature nobody got to (leave those, or suggest a label).

Use subagents to read many PRs or issues in parallel when there are more than about ten to check.

## 3. Present the plan

Write the plan in this shape, then stop and ask the user which groups or items to apply. Do not change anything before they answer, even for the "safe" group: deleting a branch or closing an issue notifies people and the user should see it first.

```markdown
# Cleanup plan: <owner/repo>
Stale threshold: <N> days. Audited <date>.

## Safe: merged or fixed (recommend)
Remote branches to delete (tip SHA kept for restore):
- `feat/x` 1a2b3c4: merged in #12 (squash)
Local branches / worktrees to delete:
- `feat/x` 1a2b3c4: in main
PRs to close:
- #14 "Title": changes already in main via #15
Issues to close as completed:
- #9 "Title": fixed by #12 (merged 2026-11-02), which <one line of what it did>

## Needs your call
- branch `spike/y` 7d8e9f0: no PR, 140 days, 3 commits touching src/cache.ts. Delete?
- PR #20 "Title": no activity 95 days, conflicts. Close as stale?
- issue #31 "Title": question answered in comment 2, no reply since. Close as completed?

## Keeping
<one line per group with counts and why, e.g. "4 branches with open PRs, 2 active branches">
```

Every row carries its evidence: the PR or commit number, the date, and what you checked. "Merged" without a number is not evidence.

## 4. Apply what was approved

Work in this order, so nothing points at a thing already gone: issues, then PRs, then remote branches, then local branches and worktrees.

**Issues.** Comment first, then close, because `gh issue close --comment` silently drops the comment if the issue is already closed.

```sh
gh issue comment <n> -R <owner/repo> --body "Fixed by #12 (merged 2026-11-02): <what it did>. Closing as part of repo cleanup."
gh issue close <n> -R <owner/repo> --reason completed        # fixed
gh issue close <n> -R <owner/repo> --reason "not planned"    # stale, won't fix, duplicate (say which in the comment)
```

**PRs.** Same pattern: `gh pr comment <n> -R <owner/repo> --body "…"` then `gh pr close <n> -R <owner/repo>`. Do not add `--delete-branch` here; branches are handled below so the tip SHA is recorded first. For a superseded PR, link the PR that replaced it.

**Remote branches.** Delete only if the branch is still at the tip the user approved (`<sha>` from the plan):

```sh
git push --force-with-lease=refs/heads/<branch>:<sha> <remote> :refs/heads/<branch>
```

`stale info` means someone pushed after the audit. Leave the branch, and report it as changed; do not fetch the new SHA and retry without asking.

Restore if needed: `git push <remote> <sha>:refs/heads/<branch>`.

**Local branches and worktrees.** `git worktree remove <path>` (never `--force` on a worktree with uncommitted changes; ask), `git worktree prune`, then delete the branch if it is still at the approved tip:

```sh
test "$(git rev-parse refs/heads/<branch>)" = "$(git rev-parse <sha>)" && git branch -D <branch>
```

`-D` is needed for squash-merged branches because git does not see them as merged; only use it on branches the audit or the user cleared. Switch away from a branch before deleting it (`git switch <default>`), and never delete the branch the user is on without saying so.

If a command fails (protected branch, missing permission, already closed), note it and go on with the rest.

## 5. Report

Report in a few lines per group: what was deleted or closed (with the tip SHAs for branches), what was left and why, and anything that failed. End with the restore command pattern for branches. If the user asked for report only, give the plan and the exact commands instead.

## Notes

- Forks' PR branches live in the contributor's fork; this skill never touches them. It can close the PR.
- `closedByPullRequestsReferences` and `closingIssuesReferences` only see closing keywords ("fixes #n"). GitHub auto-closes on merge only into the default branch, so a "fixes #n" PR merged into `develop` leaves the issue open; that is one of the most common "should be closed" cases.
- If the repo uses parent issues or sub-issues, close a parent only when all its sub-issues are closed.
