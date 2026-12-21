#!/usr/bin/env python3
"""Read-only audit of a GitHub repo's branches, worktrees, open PRs and open issues.

Prints Markdown: one table per section, each row with a suggested bucket and the
evidence for it. Changes nothing except `git fetch --prune` (which only updates
remote-tracking refs). Judge every row before acting on it.

Usage: audit.py [--repo owner/name] [--stale-days 60] [--remote origin] [--no-fetch]
Run it from inside a clone of the repo.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

NOW = datetime.now(timezone.utc)


def run(*cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"error: {' '.join(cmd)}\n{r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else None


def git(*a, check=True):
    return run("git", *a, check=check)


def gh_json(*a):
    out = run("gh", *a)
    return json.loads(out) if out else []


def age_days(iso):
    if not iso:
        return None
    return (NOW - datetime.fromisoformat(iso.replace("Z", "+00:00"))).days


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def table(title, cols, rows, note=None):
    print(f"\n## {title} ({len(rows)})\n")
    if note:
        print(note + "\n")
    if not rows:
        print("_none_")
        return
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for r in rows:
        print("| " + " | ".join(cell(c) for c in r) + " |")


def is_ancestor(a, b):
    return subprocess.run(["git", "merge-base", "--is-ancestor", a, b]).returncode == 0


def squash_state(ref, base):
    """Did ref's whole diff land on base as a squash or rebase? "merged", "changed" or None.

    Builds a throwaway commit holding ref's tree on top of the merge base (one
    commit = the squash), then asks `git cherry` whether base has a patch-equal
    commit. Also counts when every commit of ref was rebased onto base one by one.
    `git cherry` only proves the change landed once. "merged" also needs it to still be
    there in full; "changed" means base edited, removed or reverted some of it since. Git
    cannot tell a hand-resolved revert from a normal later edit, so that is a human's call.
    """
    mb = git("merge-base", base, ref, check=False)
    if not mb:
        return None
    tree, mb_tree = git("rev-parse", f"{ref}^{{tree}}"), git("rev-parse", f"{mb}^{{tree}}")
    if tree == mb_tree:
        return None  # empty branch: nothing to compare
    # commit-tree needs an identity; give it one so the audit works where git has none configured.
    squash = git("-c", "user.name=repo-audit", "-c", "user.email=repo-audit@localhost",
                 "commit-tree", tree, "-p", mb, "-m", "squash-probe")
    if not (git("cherry", base, squash, check=False) or "").startswith("-"):
        # Per-commit fallback (rebase merges). `git cherry` skips merge commits, and a
        # merge commit can carry content of its own, so only trust it without them.
        if git("rev-list", "--merges", f"{base}..{ref}", check=False):
            return None
        lines = (git("cherry", base, ref, check=False) or "").splitlines()
        if not lines or not all(l.startswith("-") for l in lines):
            return None
    # Still there? Merging ref again must change nothing. A conflict gives None, and so does git < 2.38 (main() says so).
    again = git("merge-tree", "--write-tree", base, ref, check=False)
    return "merged" if again == git("rev-parse", f"{base}^{{tree}}") else "changed"


def branch_state(ref, base):
    return "merged" if is_ancestor(ref, base) else squash_state(ref, base)


def url_parts(url):
    """(host, owner/name, is_ssh) of a git URL, lowercased; (None, None, False) if it is not one.

    Handles scheme URLs (https://, ssh://, git://, with optional user@ and :port)
    and scp-style ssh (user@host:owner/name).
    """
    m = re.match(r"^(\w+)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+?)(?:\.git)?/?$", url or "") \
        or re.match(r"^()(?:[^@/]+@)?([^/:]+):(?!//)(.+?)(?:\.git)?/?$", url or "")
    path = m.group(3).lstrip("/") if m else ""  # scp-style allows host:/owner/name
    if path.count("/") != 1:
        return None, None, False
    return m.group(2).lower(), path.lower(), m.group(1).lower() in ("", "ssh", "git+ssh")


def same_host(host, is_ssh, want):
    """True if `host` is the GitHub host `want`. An ssh host alias is resolved with `ssh -G`."""
    ok = {want, f"ssh.{want}"}
    if host in ok:
        return True
    if is_ssh:
        out = run("ssh", "-G", host, check=False) or ""
        real = next((l.split()[1].lower() for l in out.splitlines() if l.startswith("hostname ")), None)
        return real in ok
    return False


def check_remote(remote, repo, want):
    """Exit unless every fetch and push URL of `remote` points at `repo`.

    A URL with an old owner/name still works after a rename or transfer (GitHub
    redirects), so a slug that differs is resolved through `gh` before failing.
    """
    urls = [git("remote", "get-url", "--all", remote, check=False) or "",
            git("remote", "get-url", "--push", "--all", remote, check=False) or ""]
    urls = [u for block in urls for u in block.splitlines() if u]
    if not urls:
        sys.exit(f"error: no remote named `{remote}` (see `git remote -v`).")
    canon = {}
    for u in urls:
        host, slug, is_ssh = url_parts(u)
        if not host or not same_host(host, is_ssh, want):
            sys.exit(f"error: remote `{remote}` has URL {u}, which is not on {want}.\n"
                     f"Branches would be read or pushed outside the GitHub repo {repo}. Pass --remote for the "
                     f"remote that points at it (see `git remote -v`, including push URLs).")
        if slug != repo.lower() and slug not in canon:
            canon[slug] = (run("gh", "repo", "view", slug, "--json", "nameWithOwner", "-q", ".nameWithOwner",
                               check=False) or "").lower()
        if canon.get(slug, slug) != repo.lower():
            sys.exit(f"error: remote `{remote}` has URL {u}, which is not {repo}.\n"
                     f"Branches would be read or pushed in one repo and PRs/issues in another. Pass --repo "
                     f"and --remote so they match (see `git remote -v`, including push URLs).")


def same_repo(ref, repo):
    """True if a closing/closed-by reference points into `repo` (owner/name)."""
    r = ref.get("repository") or {}
    owner = (r.get("owner") or {}).get("login")
    if owner and r.get("name"):
        return f"{owner}/{r['name']}".lower() == repo.lower()
    url = ref.get("url") or ""
    return f"/{repo.lower()}/" in url.lower() if url else True


NEGATION = re.compile(r"\b(?:not|never|no longer|doesn't|does not|don't|won't|partially|partly|part of)\s+(?:\w+\s+){0,2}$", re.I)
CLOSE_KW = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s+#(\d+)\b", re.I)


def closing_keywords(text):
    """Issue numbers a PR text closes with a keyword, skipping negated ones ("does not fix #3")."""
    out = set()
    for m in CLOSE_KW.finditer(text):
        if not NEGATION.search(text[max(0, m.start() - 40):m.start()]):
            out.add(int(m.group(1)))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo")
    p.add_argument("--stale-days", type=int, default=60)
    p.add_argument("--remote", default="origin")
    p.add_argument("--no-fetch", action="store_true")
    a = p.parse_args()

    info = gh_json("repo", "view", *([a.repo] if a.repo else []), "--json",
                   "nameWithOwner,defaultBranchRef,viewerPermission,isFork,parent,url")
    # Use the current name from here on: --repo may be a pre-rename name, and GitHub's
    # PR/issue links carry the current one, so same_repo() would drop them.
    repo = info["nameWithOwner"]
    default = info["defaultBranchRef"]["name"]
    R = a.remote
    base = f"{R}/{default}"
    # The host gh found the repo on. Pin it, so later calls with a bare owner/name stay there.
    gh_host = url_parts(info["url"])[0]
    os.environ["GH_HOST"] = gh_host
    check_remote(R, repo, gh_host)
    if not a.no_fetch:
        git("fetch", "--prune", "--quiet", R)

    protected = {b["name"] for b in gh_json("api", f"repos/{repo}/branches?protected=true&per_page=100", "--paginate")} \
        if info["viewerPermission"] in ("ADMIN", "MAINTAIN", "WRITE") else set()

    fields = ("number,title,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository,"
              "mergedAt,closedAt,updatedAt,author,mergeable,reviewDecision,body,closingIssuesReferences")
    LIMIT = 5000
    prs = gh_json("pr", "list", "--repo", repo, "--state", "all", "--limit", str(LIMIT), "--json", fields)
    truncated = len(prs) >= LIMIT
    # Open PRs are what keep a branch alive, so fetch them on their own: never truncated by history.
    by_num = {pr["number"]: pr for pr in prs}
    for pr in gh_json("pr", "list", "--repo", repo, "--state", "open", "--limit", "100000", "--json", fields):
        by_num[pr["number"]] = pr
    prs = list(by_num.values())
    by_head = {}
    for pr in sorted(prs, key=lambda x: x["number"]):
        if not pr["isCrossRepository"]:
            by_head.setdefault(pr["headRefName"], []).append(pr)

    print(f"# Repo audit: {repo}\n")
    print(f"Default branch `{default}`. Stale = no activity for {a.stale_days}+ days. "
          f"Viewer permission: {info['viewerPermission']}. Audited {NOW:%Y-%m-%d %H:%M} UTC.")
    if truncated:
        print(f"\n**Only the newest {LIMIT} PRs were loaded.** Older merged or closed PRs are missing, so a branch "
              "may show no PR when it had one. Open PRs are all loaded.")
    if info["isFork"]:
        print(f"\n**This repo is a fork of {info['parent']['owner']['login']}/{info['parent']['name']}.** "
              "Check that the user means the fork, not upstream.")

    # git < 2.38 has no `merge-tree --write-tree`, so squash_state() can only say "changed" there.
    can_recheck = git("merge-tree", "--write-tree", base, base, check=False) is not None
    if not can_recheck:
        print("\n**This git is older than 2.38.** Squash and rebase merges are found, but the audit cannot check that "
              "the change is still there, so they are `ask`. Upgrade git to have them sorted.")

    def landed_but(b):
        return f"landed in {b}, but " + (f"{b} changed those lines since: edited or reverted?" if can_recheck
                                         else "this git is too old to check it is still there")

    # ---------- remote branches ----------
    rows = []
    fmt = "%(refname:short)\t%(objectname)\t%(committerdate:iso-strict)\t%(authorname)"
    for line in git("for-each-ref", f"refs/remotes/{R}", f"--format={fmt}").splitlines():
        ref, sha, date, who = line.split("\t")
        name = ref[len(R) + 1:]
        if name in ("HEAD", default) or ref == R:
            continue
        age = age_days(date)
        ahead = git("rev-list", "--count", f"{base}..{ref}")
        prl = by_head.get(name, [])
        last = prl[-1] if prl else None
        open_prs = [x for x in prl if x["state"] == "OPEN"]
        pr_txt = ", ".join(f"#{x['number']} {x['state'].lower()}" for x in prl) or "-"
        if name in protected:
            bucket, why = "keep", "protected branch"
        elif open_prs:
            bucket, why = "keep", "open PR " + ", ".join(f"#{x['number']}" for x in open_prs)
        elif is_ancestor(ref, base):
            bucket, why = "delete: merged", f"tip is in {default}"
        elif (state := squash_state(ref, base)) == "changed":
            bucket, why = "ask", landed_but(default)
        elif last and last["state"] == "MERGED" and last["headRefOid"] == sha:
            into = "" if last["baseRefName"] == default else f" into `{last['baseRefName']}`"
            bucket, why = "delete: merged", f"PR #{last['number']} merged{into} at this exact tip"
        elif state == "merged":
            bucket, why = "delete: merged", f"changes already in {default} (squash/rebase, patch-equal)"
        elif last and last["state"] == "MERGED":
            n = git("rev-list", "--count", f"{last['headRefOid']}..{ref}", check=False) or "?"
            bucket, why = "ask", f"PR #{last['number']} merged, but branch has {n} commit(s) after it"
        elif last and last["state"] == "CLOSED":
            bucket, why = "ask", f"PR #{last['number']} closed without merging {age_days(last['closedAt'])}d ago"
        elif age is not None and age >= a.stale_days:
            bucket, why = "ask", f"no PR, last commit {age}d ago"
        else:
            bucket, why = "keep", f"no PR, active ({age}d)"
        rows.append((bucket, f"`{name}`", sha[:9], f"{age}d", who, ahead, pr_txt, why))
    rows.sort(key=lambda r: r[0])
    table("Remote branches", ["bucket", "branch", "tip", "last commit", "author", f"ahead of {default}", "PRs", "evidence"],
          rows, note="Restore a deleted branch with `git push <remote> <tip>:refs/heads/<branch>` (keep the tip SHA).")

    # ---------- local branches ----------
    rows = []
    current = git("branch", "--show-current", check=False)
    wt_branches = {}
    wt_rows = []
    blocks = git("worktree", "list", "--porcelain").split("\n\n")
    for i, blk in enumerate(blocks):
        kv = {}
        for l in blk.splitlines():
            k, _, v = l.partition(" ")
            kv[k] = v
        br = kv.get("branch", "").removeprefix("refs/heads/")
        if i > 0:
            wt_branches[br] = kv.get("worktree")
            if "prunable" in kv:
                wt_rows.append(("delete: prunable", kv["worktree"], br or "-", "directory is gone: `git worktree prune`"))
            elif br == default:
                wt_rows.append(("keep", kv["worktree"], br, "checkout of the default branch"))
            elif br and (state := branch_state(br, base)):
                dirty = git("-C", kv["worktree"], "status", "--porcelain", check=False)
                why = f"branch merged into {default}" if state == "merged" else landed_but(default)
                wt_rows.append(("ask" if dirty or state != "merged" else "delete: merged", kv["worktree"], br,
                                why + ("; HAS UNCOMMITTED CHANGES" if dirty else "")))
            else:
                wt_rows.append(("keep", kv["worktree"], br or "(detached)", "branch not merged"))
    fmt = "%(refname:short)\t%(objectname)\t%(upstream:short)\t%(upstream:track)\t%(committerdate:iso-strict)"
    for line in git("for-each-ref", "refs/heads", f"--format={fmt}").splitlines():
        name, sha, up, track, date = line.split("\t")
        if name == default:
            continue
        age = age_days(date)
        unpushed = git("rev-list", "--count", f"{up}..{name}", check=False) if up and "gone" not in track else None
        state = branch_state(name, base)
        note = []
        if name == current:
            note.append("checked out here")
        if name in wt_branches:
            note.append(f"checked out in worktree {wt_branches[name]}")
        if state == "merged":
            bucket, why = "delete: merged", f"in {default}"
        elif state == "changed":
            bucket, why = "ask", landed_but(default)
        elif "gone" in track:
            bucket, why = "ask", "upstream deleted, but changes NOT in " + default
        elif not up:
            bucket, why = ("ask" if age >= a.stale_days else "keep"), f"never pushed, {age}d old"
        elif unpushed and unpushed != "0":
            bucket, why = "keep", f"{unpushed} unpushed commit(s)"
        else:
            bucket, why = "keep", "tracks a live remote branch"
        if note and bucket != "keep":
            why += "; " + "; ".join(note) + " (switch away / remove worktree first)"
        rows.append((bucket, f"`{name}`", sha[:9], up or "-", track or "-", f"{age}d", why))
    rows.sort(key=lambda r: r[0])
    table("Local branches", ["bucket", "branch", "tip", "upstream", "track", "last commit", "evidence"], rows)
    table("Worktrees", ["bucket", "path", "branch", "evidence"], wt_rows)

    # ---------- open PRs ----------
    rows = []
    closing = {}  # issue number -> merged PRs that close it (keyword or GitHub link)
    mentions = {}  # issue number -> merged PRs that only mention it
    for pr in prs:
        if pr["state"] != "MERGED":
            continue
        text = (pr["title"] or "") + " " + (pr["body"] or "")
        closes = {i["number"] for i in pr.get("closingIssuesReferences") or [] if same_repo(i, repo)}
        closes |= closing_keywords(text)
        for n in closes:
            closing.setdefault(n, []).append(pr["number"])
        for n in {int(m) for m in re.findall(r"(?<![\w/])#(\d+)\b", text)} - closes:
            mentions.setdefault(n, []).append(pr["number"])
    for pr in sorted((x for x in prs if x["state"] == "OPEN"), key=lambda x: x["number"]):
        age = age_days(pr["updatedAt"])
        flags = []
        if pr["isDraft"]:
            flags.append("draft")
        if pr["mergeable"] == "CONFLICTING":
            flags.append("conflicts")
        if pr["reviewDecision"]:
            flags.append(pr["reviewDecision"].lower())
        head_ref = f"{R}/{pr['headRefName']}"
        pr_base = f"{R}/{pr['baseRefName']}"
        landed = changed = False
        if not pr["isCrossRepository"] and git("rev-parse", "--verify", "-q", head_ref, check=False):
            # Judge against the PR's own base: a backport into release/* has not landed just because main has it.
            if git("rev-parse", "--verify", "-q", pr_base, check=False):
                state = branch_state(head_ref, pr_base)
                landed, changed = state == "merged", state == "changed"
        elif not pr["isCrossRepository"]:
            flags.append("head branch deleted")
        dupes = [x["number"] for x in by_head.get(pr["headRefName"], []) if x["state"] == "MERGED"] \
            if not pr["isCrossRepository"] else []
        same_issue = sorted({m for i in pr.get("closingIssuesReferences") or [] if same_repo(i, repo)
                             for m in closing.get(i["number"], []) if by_num[m]["mergedAt"]})
        if landed:
            bucket, why = "close: landed", f"its changes are already in its base `{pr['baseRefName']}`"
        elif changed:
            bucket, why = "ask", landed_but(f"`{pr['baseRefName']}`")
        elif dupes:
            bucket, why = "ask", f"same branch already merged in " + ", ".join(f"#{d}" for d in dupes)
        elif same_issue:
            bucket, why = "ask", "its issue was already fixed by merged " + ", ".join(f"#{d}" for d in same_issue)
        elif "head branch deleted" in flags:
            bucket, why = "ask", "head branch is gone"
        elif age >= a.stale_days:
            bucket, why = "ask", f"no activity for {age}d"
        else:
            bucket, why = "keep", "active"
        rows.append((bucket, f"#{pr['number']}", pr["title"], (pr["author"] or {}).get("login") or "ghost", pr["headRefName"],
                     f"{age}d", ", ".join(flags) or "-", why))
    rows.sort(key=lambda r: r[0])
    table("Open pull requests", ["bucket", "PR", "title", "author", "head", "last activity", "flags", "evidence"], rows)

    # ---------- open issues ----------
    main_log = git("log", base, "--format=%h%x09%s%x09%b%x1e")
    commits = {}
    for entry in main_log.split("\x1e"):
        parts = entry.strip().split("\t", 1)
        if len(parts) < 2:
            continue
        for n in set(re.findall(r"(?<![\w/])#(\d+)\b", parts[1])):
            commits.setdefault(int(n), []).append(parts[0])
    issues = gh_json("issue", "list", "--repo", repo, "--state", "open", "--limit", "100000", "--json",
                     "number,title,labels,updatedAt,createdAt,closedByPullRequestsReferences,assignees,comments")
    rows = []
    for it in sorted(issues, key=lambda x: x["number"]):
        n = it["number"]
        age = age_days(it["updatedAt"])
        linked = [r["number"] for r in it.get("closedByPullRequestsReferences") or [] if same_repo(r, repo)]
        closers = sorted(set(closing.get(n, [])) | {x for x in linked if by_num.get(x, {}).get("state") == "MERGED"})
        linked_open = [x for x in linked if by_num.get(x, {}).get("state") == "OPEN"]
        mention = sorted(set(mentions.get(n, [])) - set(closers))
        cms = commits.get(n, [])[:5]

        def pr_ref(x):
            b = by_num[x]["baseRefName"]
            return f"#{x}" + ("" if b == default else f" (into `{b}`)")
        ev = []
        if closers:
            ev.append("merged PR with closing keyword: " + ", ".join(pr_ref(x) for x in closers))
        if linked_open:
            ev.append("open PR: " + ", ".join(f"#{x}" for x in linked_open))
        if mention:
            ev.append("merged PRs mention it: " + ", ".join(pr_ref(x) for x in mention))
        if cms:
            ev.append(f"{default} commits mention it: " + " ".join(cms))
        reopened = None
        if closers:
            # Someone reopening the issue after the fix merged outranks the old "fixes #n".
            merged_at = min(by_num[x]["mergedAt"] for x in closers if by_num[x].get("mergedAt"))
            reopened = run("gh", "api", f"repos/{repo}/issues/{n}/events", "--paginate", "--jq",
                           f'[.[] | select(.event == "reopened" and .created_at > "{merged_at}") | .created_at] | last // empty',
                           check=False)
        if closers and reopened is None:
            # Failed lookup (rate limit, network): don't assume "not reopened".
            bucket = "ask: reopen history unknown"
            ev.append("could not read the issue's events; check whether it was reopened")
        elif closers and reopened:
            bucket = "ask: reopened"
            ev.append(f"reopened {reopened[:10]}, after the fix merged")
        elif closers and linked_open:
            bucket = "ask: open PR still linked"
        elif closers:
            bucket = "close: fixed"
        elif mention or cms:
            bucket = "ask: maybe fixed"
        elif linked_open:
            bucket = "keep"
        elif age >= a.stale_days:
            bucket = "ask: stale"
            ev.append(f"no activity for {age}d, {len(it['comments'])} comment(s)")
        else:
            bucket = "keep"
        labels = ",".join(l["name"] for l in it["labels"]) or "-"
        rows.append((bucket, f"#{n}", it["title"], labels, f"{age}d", "; ".join(ev) or "-"))
    rows.sort(key=lambda r: r[0])
    table("Open issues", ["bucket", "issue", "title", "labels", "last activity", "evidence"], rows,
          note="`close: fixed` means a merged PR says it fixes the issue; check it did all of it. "
               "`ask: maybe fixed` means a mention only. Read the PR or commit against the issue before closing.")


if __name__ == "__main__":
    main()
