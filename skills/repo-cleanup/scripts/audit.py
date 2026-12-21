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


def squash_merged(ref, base):
    """True if ref's whole diff already landed on base as one squash or rebase.

    Builds a throwaway commit holding ref's tree on top of the merge base (one
    commit = the squash), then asks `git cherry` whether base has a patch-equal
    commit. Also true when every commit of ref was rebased onto base one by one.
    """
    mb = git("merge-base", base, ref, check=False)
    if not mb:
        return False
    tree = git("rev-parse", f"{ref}^{{tree}}")
    if tree == git("rev-parse", f"{mb}^{{tree}}"):
        return False  # empty branch: nothing to compare
    tmp = git("commit-tree", tree, "-p", mb, "-m", "squash-probe")
    if (git("cherry", base, tmp, check=False) or "").startswith("-"):
        return True
    lines = (git("cherry", base, ref, check=False) or "").splitlines()
    return bool(lines) and all(l.startswith("-") for l in lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo")
    p.add_argument("--stale-days", type=int, default=60)
    p.add_argument("--remote", default="origin")
    p.add_argument("--no-fetch", action="store_true")
    a = p.parse_args()

    repo = a.repo or run("gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner")
    info = gh_json("repo", "view", repo, "--json", "defaultBranchRef,viewerPermission,isFork,parent")
    default = info["defaultBranchRef"]["name"]
    R = a.remote
    base = f"{R}/{default}"
    if not a.no_fetch:
        git("fetch", "--prune", "--quiet", R)

    protected = {b["name"] for b in gh_json("api", f"repos/{repo}/branches?protected=true&per_page=100", "--paginate")} \
        if info["viewerPermission"] in ("ADMIN", "MAINTAIN", "WRITE") else set()

    prs = gh_json("pr", "list", "--repo", repo, "--state", "all", "--limit", "1000", "--json",
                  "number,title,state,isDraft,headRefName,headRefOid,baseRefName,isCrossRepository,"
                  "mergedAt,closedAt,updatedAt,author,mergeable,reviewDecision,body,closingIssuesReferences")
    by_num = {pr["number"]: pr for pr in prs}
    by_head = {}
    for pr in sorted(prs, key=lambda x: x["number"]):
        if not pr["isCrossRepository"]:
            by_head.setdefault(pr["headRefName"], []).append(pr)

    print(f"# Repo audit: {repo}\n")
    print(f"Default branch `{default}`. Stale = no activity for {a.stale_days}+ days. "
          f"Viewer permission: {info['viewerPermission']}. Audited {NOW:%Y-%m-%d %H:%M} UTC.")
    if info["isFork"]:
        print(f"\n**This repo is a fork of {info['parent']['owner']['login']}/{info['parent']['name']}.** "
              "Check that the user means the fork, not upstream.")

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
        pr_txt = ", ".join(f"#{x['number']} {x['state'].lower()}" for x in prl) or "-"
        if name in protected:
            bucket, why = "keep", "protected branch"
        elif last and last["state"] == "OPEN":
            bucket, why = "keep", f"open PR #{last['number']}"
        elif is_ancestor(ref, base):
            bucket, why = "delete: merged", f"tip is in {default}"
        elif last and last["state"] == "MERGED" and last["headRefOid"] == sha:
            into = "" if last["baseRefName"] == default else f" into `{last['baseRefName']}`"
            bucket, why = "delete: merged", f"PR #{last['number']} merged{into} at this exact tip"
        elif squash_merged(ref, base):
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
            elif br and (is_ancestor(br, base) or squash_merged(br, base)):
                dirty = git("-C", kv["worktree"], "status", "--porcelain", check=False)
                wt_rows.append(("ask" if dirty else "delete: merged", kv["worktree"], br,
                                f"branch merged into {default}" + ("; HAS UNCOMMITTED CHANGES" if dirty else "")))
            else:
                wt_rows.append(("keep", kv["worktree"], br or "(detached)", "branch not merged"))
    fmt = "%(refname:short)\t%(upstream:short)\t%(upstream:track)\t%(committerdate:iso-strict)"
    for line in git("for-each-ref", "refs/heads", f"--format={fmt}").splitlines():
        name, up, track, date = line.split("\t")
        if name == default:
            continue
        age = age_days(date)
        unpushed = git("rev-list", "--count", f"{up}..{name}", check=False) if up and "gone" not in track else None
        merged = is_ancestor(name, base) or squash_merged(name, base)
        note = []
        if name == current:
            note.append("checked out here")
        if name in wt_branches:
            note.append(f"checked out in worktree {wt_branches[name]}")
        if merged:
            bucket, why = "delete: merged", f"in {default}"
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
        rows.append((bucket, f"`{name}`", up or "-", track or "-", f"{age}d", why))
    rows.sort(key=lambda r: r[0])
    table("Local branches", ["bucket", "branch", "upstream", "track", "last commit", "evidence"], rows)
    table("Worktrees", ["bucket", "path", "branch", "evidence"], wt_rows)

    # ---------- open PRs ----------
    rows = []
    closing = {}  # issue number -> merged PRs that close it (keyword or GitHub link)
    mentions = {}  # issue number -> merged PRs that only mention it
    kw = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s+#(\d+)\b", re.I)
    for pr in prs:
        if pr["state"] != "MERGED":
            continue
        text = (pr["title"] or "") + " " + (pr["body"] or "")
        closes = {i["number"] for i in pr.get("closingIssuesReferences") or []}
        closes |= {int(m) for m in kw.findall(text)}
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
        landed = False
        if not pr["isCrossRepository"] and git("rev-parse", "--verify", "-q", head_ref, check=False):
            landed = is_ancestor(head_ref, base) or squash_merged(head_ref, base)
        elif not pr["isCrossRepository"]:
            flags.append("head branch deleted")
        dupes = [x["number"] for x in by_head.get(pr["headRefName"], []) if x["state"] == "MERGED"] \
            if not pr["isCrossRepository"] else []
        same_issue = sorted({m for i in pr.get("closingIssuesReferences") or [] for m in closing.get(i["number"], [])
                             if by_num[m]["mergedAt"]})
        if landed:
            bucket, why = "close: landed", f"its changes are already in {default}"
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
        rows.append((bucket, f"#{pr['number']}", pr["title"], pr["author"]["login"], pr["headRefName"],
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
    issues = gh_json("issue", "list", "--repo", repo, "--state", "open", "--limit", "1000", "--json",
                     "number,title,labels,updatedAt,createdAt,closedByPullRequestsReferences,assignees,comments")
    rows = []
    for it in sorted(issues, key=lambda x: x["number"]):
        n = it["number"]
        age = age_days(it["updatedAt"])
        linked = [r["number"] for r in it.get("closedByPullRequestsReferences") or []]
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
        if closers:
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
