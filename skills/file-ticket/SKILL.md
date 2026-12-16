---
name: file-ticket
description: File a GitHub issue from one line and a screenshot (a bug, enhancement, feature or spec), following the repo's issue-tracker and triage-label docs, and save the screenshot where the user can drag it into the issue, since gh cannot upload images. Also reviews all open issues as a status report (fixed, in progress, pending, blocked) and closes the ones whose fix is merged. Use whenever the user says "file a bug", "file a ticket", "raise an issue", "log this", "create a ticket for…", pastes a screenshot with a one-line complaint, or asks for an issue status report or to close merged/fixed issues, even if they never say "GitHub".
---

# File a ticket

The user gives one line, often with a screenshot, and expects a complete issue that an agent or a person can act on without asking. Two jobs live here: **filing** and **reviewing**.

## Before the first write

Read the repo's own rules if they exist, and follow them over anything here:

- `docs/agents/issue-tracker.md`: how issues are created, linked, blocked and closed.
- `docs/agents/triage-labels.md`: which label strings stand for the triage roles.
- `GLOSSARY.md`, `CONTEXT.md` or a domain doc: use its terms in titles and bodies.

Check the target with `gh repo view --json nameWithOwner`. File only into the user's own repo. In a fork, `gh` can default to the upstream repo.

## Filing

1. **Read the screenshot first.** It usually says more than the line does: which screen, which state, what is wrong. Write down what it shows in words, because the issue body must stand without the image.
2. **Find the code.** Grep for the component, command or text on screen. A "Where" section with file and line hints saves the implementer a search. Done when you can name the file and the condition that causes it, or you say that you could not.
3. **Search for a duplicate.** Run `gh issue list --state all --search "<key words>"`. If an open issue already covers it, comment on that issue instead and tell the user. If a closed one does, say so, and file a new issue that links to it ("Regressed from #n").
4. **Pick the type and labels.**
   - Bug: something works wrong. Labels `bug` + the needs-triage label.
   - Enhancement or feature: a change to how something works, or a new thing. Labels `enhancement` + the needs-triage label.
   - Spec: a larger piece split into tickets. Title `Spec: <destination>`. Use the repo's parent/sub-issue and blocking conventions for the children, and give a child the ready-for-agent label only when it is fully specified.
   Use only labels that exist (`gh label list`). Do not create new ones without asking.
5. **Write the body.** Use the template for the type, below. Write the title as the problem or the change in plain words, not as "Bug:" plus a vague noun. Use a heredoc or `--body-file` so the Markdown survives the shell.
6. **Create it.** `gh issue create --title … --label … --body-file …`. Note the number.
7. **Attach the screenshot.** `gh` cannot upload images. Run `scripts/stash-screenshot.sh <image> <number>`. It copies the image to `~/Desktop/issue-screenshots/<owner>-<repo>-<number>.png`, shows it in Finder and opens the issue in the browser, so the user drags it into a comment. Pasted chat images are files on disk. In T3 Code, a pasted image is at `~/.t3/userdata/attachments/<attachmentId>.png`, where the id is in the message's attachment context. If you cannot find the file, say so and do not guess.
8. **Report.** Give the issue URL, its labels, and the screenshot path, in a few lines.

### Bug body

```markdown
## What happens
<steps and the wrong result, in the product's terms>

## Expected
<what should happen instead>

## Why it is a bug
<only if it is not obvious: what it breaks, or which spec or design rule it goes against>

## Where
<files, functions and lines; the condition that causes it, if found>

## Screenshot
<what the screenshot shows, in words>. Image: attach `<saved path>`.
```

### Enhancement or feature body

```markdown
## Proposal
<the change, in one or two sentences>

## What changes
<words the user sees, behaviour, code, docs: one list per area>

## Why
<the problem it solves or the rule it follows>

## Where
<files and lines that change>

## Screenshot
<if one was given, as above>
```

Link related issues in the body ("Follows #n", "Related: #n").

## Reviewing all issues

When the user asks for a status report, run `scripts/issue-status.sh`. It prints one line per open issue: labels, open blockers, linked PRs, merged PRs that mention it, and commits on the default branch that mention it. Then judge each issue. A mention is not proof: read the PR or commit and the issue's acceptance criteria before you call an issue fixed.

Report in groups, one line per issue with its number, title and evidence:

- **Fixed, still open:** merged work covers it. Give the PR or commit.
- **In progress:** an open PR or branch.
- **Ready:** has the ready-for-agent or ready-for-human label and no open blockers.
- **Blocked:** has open blockers. Name them.
- **Needs triage or info.**

## Closing merged issues

Close only when the user asks, and only issues in **Fixed, still open**. For each one, first comment with the evidence: the PR or commit that fixed it, and what was checked (tests run, or "read in the code, not run"). Then close it. Comment first, because `gh issue close --comment` drops the comment on an already-closed issue. Then list what you closed and what you left open, with the reason.
