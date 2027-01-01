# sfstack

Start From Skills: agent skills from StartFromCo, installable with the [skills](https://skills.sh) CLI.

[![skills.sh](https://skills.sh/b/startfromco/sfstack)](https://skills.sh/startfromco/sfstack)

## Install

```bash
# Pick skills from this repo interactively
npx skills add startfromco/sfstack

# Install one skill into a specific agent
npx skills add startfromco/sfstack --skill <skill-name> -a claude-code

# Update installed skills
npx skills update
```

## Skills

| Skill | Description |
| ----- | ----------- |
| [app-icon](skills/app-icon/SKILL.md) | Design, build and install a macOS app icon from an SVG: variants, `.icns`, Dock-size previews, install and revert. Flat, 12px grid, reads at Dock size. |
| [excalidraw-diagram](skills/excalidraw-diagram/SKILL.md) | Draw an editable Excalidraw diagram from a short spec: text-sized shapes, bound arrows, a PNG or SVG render and a layout check for overlaps, crossings and unreadable text. |
| [file-ticket](skills/file-ticket/SKILL.md) | File a GitHub issue from one line and a screenshot, following the repo's tracker and triage-label docs; report on all open issues. |
| [repo-cleanup](skills/repo-cleanup/SKILL.md) | Audit branches, worktrees, PRs and issues; delete merged (incl. squash-merged) and dead branches, close landed or stale PRs and already-fixed issues, after you approve the plan. |
| [reverse-engineer-for-migration](skills/reverse-engineer-for-migration/SKILL.md) | Reverse-engineer an existing codebase (required in context) into a tech-agnostic Functional Spec, architecture/state-machine docs, researched target stack plan, and behavioral oracle for a 100% feature-parity rebuild. |

## Rules

Cursor-format rule files (`.mdc`) in `rules/`. The skills CLI does not install them; copy the file into your project.

| Rule | Applies to | Description |
| ---- | ---------- | ----------- |
| [avoid-use-effect](rules/avoid-use-effect.mdc) | `**/*.tsx`, `**/*.jsx` | Prefer event handlers, ref callbacks, `use`, Actions and `useEffectEvent` over `useEffect`, with good and bad examples. |

## Add a skill

1. Copy `skills/_template/` to `skills/<skill-name>/`. The folder name should match the skill name.
2. In `SKILL.md`, set `name` (lowercase, hyphens allowed, unique in this repo) and `description` (what it does and when to use it). Remove `metadata.internal`.
3. Put any scripts or reference files the skill uses next to its `SKILL.md`.
4. Add the skill to the table above. To group skills on the skills.sh page, add a group to `groupings` in `skills.sh.json`.
5. Test locally: `npx skills add ./skills --list`.

The repo appears on skills.sh after the first `npx skills add startfromco/sfstack` run with telemetry on. There is no submission step.
