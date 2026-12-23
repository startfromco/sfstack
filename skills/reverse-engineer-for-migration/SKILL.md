---
name: reverse-engineer-for-migration
description: Use ONLY when an existing codebase is present and readable in context to reverse-engineer it into a technology-agnostic Functional Specification, architecture and state-machine docs, existing vs. researched target stack plan, and behavioral verification oracle for a 100% feature-parity rebuild. Do not run without a real codebase in context.
---

# Reverse-Engineer Codebase for Migration

Turn an existing codebase into a verifiable migration specification pack under `docs/reverse-engineering/`. A coding agent given this pack and the approved target stack must be able to rebuild the application with 100% feature parity and prove equivalence against the legacy system.

**You are the manager.** Subagents ("workers") do all the analysis, running, research, writing and checking. You plan, dispatch, track progress, talk to the user, and hold sign-off.

## Preconditions (Hard Gate)

Check both before anything else. If either fails, stop and tell the user what is missing.

1. **A real codebase is readable.** List the target repository's top-level files to confirm. A verbal description, PRD, screenshot or general knowledge is not a substitute: ask for a local path, workspace or repository URL and wait.
2. **You can dispatch subagents that read, run commands and write files.** Doing this work in one context exhausts it partway through and loses the evidence, so there is no single-agent fallback.

## Manager Context Budget

Each manager session must fit in a 200k-token context without relying on compaction. Source code is what fills a context, so it only ever enters a worker's.

**Budget by worker count.** Each worker costs you about 1.5k tokens (brief, report, bookkeeping) on top of about 25k at the start. Expect a run to need: slices + 2 per 5 features + about 30. Up to 75 workers fits in one session. Above that, plan session breaks at the end of Phase 2 or 3, or between areas, and tell the user so when you ask for approval.

**You read:** this file, `.work/state.md`, `.work/interview.md`, `.work/decisions.md`, `.work/playback.md`, `.work/features.tsv`, worker reports, and the output of `scripts/pack.py`. When the user asks about something specific, have a worker answer it, or read just that section of the finished document.

**Workers read everything else:** source, git history, app output, web pages, the files in `references/`, and the pack documents.

**Dispatch by path.** Workers read their own instructions, so a brief is a few lines of pointers:

```text
Read <skill-dir>/references/worker-guide.md: "Rules for every worker" and "Role: <role>". Follow them.
Repo: <absolute path>   (pack: docs/reverse-engineering in the repo)
Assignment: <slice name, feature IDs, or document>
You own (write only these): <paths>
Extra context: <one or two lines, only if this worker needs something not on disk>
```

**Reports are capped at 150 words** (format in the worker guide): status, files written, counts, blockers. If a report runs long or pastes findings, act on its status and leave the detail on disk.

**One owner per file.** Two workers never write the same file at the same time.

**At most 5 workers at once.** Within a phase, start the next as one finishes. Only one worker at a time may run the legacy app, because ports and databases collide.

**When a worker fails:** `SPLIT` means the assignment was too big, so dispatch the parts it proposes (for an analyst, first have a scout make the same split in `slices.tsv`). `BLOCKED` or a missing file means one fresh worker with the blocker stated. If that fails too, record it in `state.md` as an open question and continue.

### Progress file

Keep `docs/reverse-engineering/.work/state.md` current: source commit, current phase, user approvals, and one line per assignment (`pending` / `running` / `done` / `open`). It is what makes a run survive a lost or full context, and it is only useful if it is true at the moment the session dies. So put the update in the same step as the dispatch: write `running` lines for the workers you are about to start and `done` for those that have reported, then dispatch.

- **On start:** if `state.md` exists, resume from it. Verify that the files marked `done` exist, and redispatch anything marked `running`. If the repo is no longer at the recorded source commit, ask the user whether to return to that commit or start again, because the citations point at it.
- **When you have dispatched 75 workers in this session**, or compaction has happened: finish the current batch, update `state.md`, then ask the user to continue in a new session.

## Deliverable Layout

```text
docs/reverse-engineering/
├── INDEX.md                             # Entry map, feature index, drive command, reading order
├── 01-functional-spec/                  # Strictly tech-agnostic FSD
│   ├── README.md                        # Purpose, actors, auth, data model, packaging, feature index
│   └── F-XX-<feature>.md                # One file per feature
├── 02-software-spec.md                  # System FRs, NFRs, interfaces, constraints, acceptance criteria
├── 03-architecture.md                   # Current C4/component architecture, boundaries, topology
├── 04-existing-stack.md                 # Current stack inventory + anti-patterns, bandaids, git hotspots
├── 05-tech-specs/
│   ├── README.md                        # Subsystem index
│   └── <slice>.md                       # Deep technical spec per slice; holds the file:line evidence
├── 06-state-machines.md                 # Explicit and implicit state machines, statecharts, invariants
├── 07-target-architecture-and-stack.md  # Researched, user-approved target architecture, stack, ADRs
├── 08-migration-and-parity-plan.md      # Parity matrix, data/auth migration, oracle, roadmap
├── oracle/                              # Drive script, golden fixtures, snapshots (when the app runs)
├── mockups/                             # Optional HTML mockups for core UI flows
└── .work/                               # Run state, worker notes and check results; not a deliverable
```

## Workflow

Run the phases in order. Each ends when its **Done** line is true and `state.md` names the next phase as current.

### Phase 1: Scan and split

Dispatch in parallel:
- **Scout**: inventories the repo and splits it into slices of at most 60k tokens of source each, writing `.work/slices.tsv`.
- **History miner**: finds reverts, hotfixes and churn hotspots, writing `.work/notes/history.md`.

Then run `python3 <skill-dir>/scripts/pack.py slices --repo <repo>`. It prints slice sizes and any unassigned files; send problems back to a scout.

**Ask the user once before the main batch.** Show the slices, the expected number of workers and sessions, and that the legacy app will be run locally. Wait for approval.

**Large repos:** when slices alone exceed about 40, have the scout group slices into areas. Run Phase 2 and the catalogue step one area at a time, updating `state.md` after each, with a new session between areas. The boot and oracle assignments happen once, for the first and last area; probe runs per area, with that area's slices named in its assignment.

**Done:** every source and documentation file belongs to a slice, no slice is over the limit, and the user has approved.

### Phase 2: Analyse

1. Dispatch one **analyst** per slice. Each writes `05-tech-specs/<slice>.md` and `.work/notes/<slice>.md`. Alongside them, dispatch one **runtime operator** with the assignment "boot", which works in a disposable copy of the repo.
2. When both have finished, dispatch the **runtime operator** twice more, one after the other: "probe" settles the analysts' runtime questions and reproduces suspected defects, then "oracle" builds the replayable parity oracle. They are separate workers because one worker doing both runs short and leaves the oracle thin. If boot was blocked, skip both; affected behaviour stays `inferred (static)`.

**Done:** every slice has both files, and `.work/notes/runtime.md` holds either a working drive command or the exact blocker. If the app runs, `oracle/` holds saved outputs and a comparison command that has been seen to pass and to fail.

### Phase 3: Document the current state

1. Dispatch the **cataloguer**. It merges candidate features from all notes and assigns the global `F-XX` IDs in `.work/features.tsv`. It runs alone because every later worker relies on those IDs.
2. Dispatch **feature writers** (about 5 related features each) and one **document author** each for: `01-functional-spec/README.md`, `02-software-spec.md`, `03-architecture.md`, `04-existing-stack.md`, `06-state-machines.md`, `05-tech-specs/README.md`.
3. Run `pack.py check --repo <repo> --stage spec`.
4. Dispatch **checkers** (about 5 features each, plus one for `01-functional-spec/README.md` and `oracle/`, and one for documents 02, 03, 04 and 06). They are always different workers from the authors. The `check` column of `features.tsv` says which features are checked in full.
5. Send failures from steps 3 and 4 to fix workers by pointing at the file in `.work/checks/` (`pack.py` saves its full list as `pack-check.md`). Each fix worker owns the documents it corrects and one file you name in its brief for findings it rejects, such as `.work/checks/disputed-1.md`, with a new number for every fix worker. Then recheck, passing the checker the original check files and those disputed files. After two rounds, record what remains as an open question.

**Done:** the spec check passes and every feature has a checker verdict, or its gap is an open question.

### Phase 4: Interview the user

Only you can talk to the user, so a worker prepares and you ask.

1. Dispatch the **interview preparer**. It writes `.work/interview.md`: the decision tree, with a recommended answer for each question grounded in the pack.
2. Ask in **rounds**. Each round holds only the **frontier**: questions whose prerequisites are settled. Number them, give the recommendation, and word them so "yes" accepts it. Ask for decisions and priorities; have a worker look up any fact.
3. After each round, append the answers to `.work/decisions.md`.

**Done:** every branch in `interview.md` has the user's answer or their acceptance of the default.

### Phase 5: Research before committing

1. Dispatch one **researcher** per group of related technologies, then one for compatibility across the whole stack. They check live official sources and write `.work/research/<topic>.md`.
2. If a report flags a conflict, risk or clearly better option, take it to the user as another round and record the answer.

**Done:** every proposed core technology has a verified version and source, and no conflict is unresolved.

### Phase 6: Shared understanding and sign-off

1. Dispatch the **playback drafter** to write `.work/playback.md`. Show it to the user: scope, parity bar, cuts, target stack, UI direction, data and auth migration, NFR targets, top risks.
2. If the UI is changing, offer HTML mockups of the core flows, built by a **mockup builder**.
3. **Wait for the user's explicit sign-off.** Record it with the date in `.work/decisions.md`.
4. Dispatch one **document author** for `07-target-architecture-and-stack.md`. When it finishes, dispatch one more to fill in the target-side fields of `02-software-spec.md`, `04-existing-stack.md` and `06-state-machines.md`.

**Done:** sign-off is recorded, 07 exists, and no target field is still pending.

### Phase 7: Migration plan and quality gate

1. Dispatch one **document author** for `08-migration-and-parity-plan.md`, then one for `INDEX.md`.
2. Run `pack.py check --repo <repo> --stage final`.
3. Dispatch **checkers** for 07 with 08 (every stack choice traces to research and a recorded decision; data and auth migration checked in full) and for whatever changed in 02, 04 and 06.
4. Fix and recheck as in Phase 3.

**Done:** the final check passes and every checker verdict is a pass or a listed open question.

Leave the pack uncommitted unless the user asked for a commit. Hand off with: where the pack is, feature count, how much was verified at runtime versus read from source (`pack.py check` prints the counts), every open question, and any check that did not pass.
