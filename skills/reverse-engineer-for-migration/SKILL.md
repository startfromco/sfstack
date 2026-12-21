---
name: reverse-engineer-for-migration
description: Use ONLY when an existing codebase is present and readable in context to reverse-engineer it into a technology-agnostic Functional Specification, architecture and state-machine docs, existing vs. researched target stack plan, and behavioral verification oracle for a 100% feature-parity rebuild. Do not run without a real codebase in context.
---

# Reverse-Engineer Codebase for Migration

Turn an existing codebase into a complete, verifiable migration specification pack under `docs/reverse-engineering/`. A downstream coding agent given this pack and the approved target stack must be able to rebuild the application from scratch with 100% feature parity and prove equivalence against the legacy system.

## Precondition: Codebase Required (Hard Gate)

This skill **only** runs when an actual codebase is present and readable in context (an open workspace/repository, an accessible local path, or directly attached source files).

1. Before starting Phase 1, verify you can list and read real source files from the target repository.
2. **If no codebase is in context, stop immediately.** Do not guess, extrapolate, or generate any specification document from a verbal description, PRD alone, screenshot, or general knowledge.
3. Ask the user to provide or open the codebase (local path, workspace, or repository URL to inspect) and wait until source files are confirmed readable before proceeding.

## Core Principles

- **Evidence over guessing.** Cite `file:line`, git commits, or observed runtime output for every non-trivial claim. Label each claim `verified (runtime)`, `inferred (static)`, or `unknown`. Never invent behavior.
- **Separate "what" from "how".** Keep `01-functional-spec.md` 100% technology-agnostic. Put current implementation details in Existing Stack, Architecture, and Tech Specs, and future choices in Target Architecture and Stack.
- **Inverted Pyramid of Constraints.** Push guarantees as high up the hierarchy as possible: (1) target architecture and typed APIs, (2) schemas, linters, CI gates, and executable checks, (3) concise specs, (4) human review. Pair prose requirements with machine-checkable acceptance criteria and contracts.
- **Fix root causes, not legacy bandaids.** Catalog existing hacks, lint/type suppressions, and git-revert hotspots so the rebuild eliminates them instead of porting them forward.
- **Shift left and prove it works.** Boot and exercise the real app whenever feasible to capture runtime ground truth and golden oracle fixtures.
- **Context-window discipline.** Keep documents modular, scannable, and table/diagram-driven under `docs/reverse-engineering/`, indexed by a lean `INDEX.md` so rebuild agents load only the slice they need per task.

## Deliverable Layout

Write all outputs under `docs/reverse-engineering/`:

```text
docs/reverse-engineering/
├── INDEX.md                             # Lean entry map, feature index, drive command, reading order
├── 01-functional-spec.md                # Strictly tech-agnostic FSD, organised by feature
├── 02-software-spec.md                  # System-level FRs, NFRs, interfaces, constraints, acceptance criteria
├── 03-architecture.md                   # Current C4/component architecture, boundaries, runtime topology
├── 04-existing-stack.md                 # Current stack inventory + anti-patterns, bandaids & git hotspots
├── 05-tech-specs/
│   ├── README.md                        # Subsystem index
│   └── <subsystem-or-feature>.md        # Deep technical specs per major subsystem/feature
├── 06-state-machines.md                 # Explicit & implicit state machines, Mermaid statecharts, invariants
├── 07-target-architecture-and-stack.md  # Researched, user-approved target architecture, stack & ADRs
├── 08-migration-and-parity-plan.md      # Parity matrix, data/auth migration, oracle, adversarial tests, roadmap
├── oracle/                              # Optional: runnable drive script, golden I/O fixtures, snapshots
└── mockups/                             # Optional: interactive HTML mockups for core UI flows
```

Load the supporting guides as you enter each phase:
- Templates and checklists for all 9 documents: `references/document-templates.md`
- User interview and pre-commitment research protocol: `references/probe-and-research-guide.md`
- Running the legacy app, behavioral oracle, adversarial tests, and state-machine verification: `references/verification-and-parity.md`

## Workflow

Execute these 7 phases in order only after the Codebase Required precondition passes. Do not skip Phase 4 or Phase 5 before writing `07-target-architecture-and-stack.md`.

### Phase 1: Repo Reconnaissance & Git-History Mining

1. Map the repository layout: entry points, routes/pages, API handlers, schemas/migrations, auth/session code, background jobs/queues, config, build/packaging, and CI pipelines.
2. Mine git history (`git log`) for reverts, hotfix commits, and high-churn files. Bugs fixed twice almost always hide an unwritten business rule or fragile invariant.
3. Hunt viral anti-patterns and bandaids: type/lint suppressions (`@ts-ignore`, `@ts-expect-error`, `eslint-disable`, `# noqa`, `#[allow(...)]`), swallowed errors, magic timeouts, and duplicated workarounds. Record each with `file:line` and its root-cause fix for `04-existing-stack.md`.

### Phase 2: Run & Probe the Codebase (Runtime Ground Truth)

Read `references/verification-and-parity.md` before running anything.

1. Attempt to build, boot, and exercise the existing app safely in an isolated local environment (test suite, API endpoints, UI routes, CLI commands, DB inspection). Never touch production data or external write endpoints.
2. Use runtime execution to resolve every ambiguity static reading leaves behind: actual response shapes, auth cookie/header behavior, validation errors, default values, seed data, and UI states.
3. Record a single runnable drive command and doctor check in `INDEX.md` so downstream rebuild agents are not a "brain in a vat".
4. Capture domain-matched golden oracle artifacts under `oracle/` (API snapshots, golden I/O fixtures, DB state diffs, UI screenshots/traces) for critical flows. **Redact secrets and PII before persisting** (tokens, cookies, password hashes, real emails/names/payment data → stable placeholders); prefer synthetic seed data. See `references/verification-and-parity.md`.
5. If the app cannot boot locally (missing secrets, proprietary infra, broken native deps), document the exact blocker, what was attempted, and mark affected behaviors `inferred (static)` or `unknown`.

### Phase 3: Extract Current-State Documentation

Read `references/document-templates.md` and write:

1. `01-functional-spec.md` (FSD) — exhaustive list of every feature organised by feature, covering functionality, UI (screens, components, states, interactions, flows, responsive and accessibility behavior), backend operations (inputs, outputs, contracts, errors, side effects), stored data (entities, relationships, constraints, retention, invariants), authentication and authorization (actors, roles, sessions, permissions, trust boundaries), and packaging/distribution.
2. **Mandatory FSD Tech-Leak Check:** Scan `01-functional-spec.md` for framework, library, database brand, ORM, language, or vendor names (e.g., React, FastAPI, Postgres, Prisma, Redux, JWT library names, Docker). Rewrite any leak in technology-agnostic domain terms. A coding agent reading only `01-functional-spec.md` plus target stack choices must be able to rebuild the entire app cleanly.
3. `02-software-spec.md` (SSD) — system-level FRs plus **measured legacy NFR baselines** (performance, security, reliability, observability, compliance, scalability), external interfaces, and observed constraints. Mark any *target* NFR, budget, or release criterion as `provisional` / `TBD — pending user interview`; do not invent signed-off targets here. Finalize them in Phase 6 after interview and sign-off.
4. `03-architecture.md` — current application architecture (C4/component Mermaid diagrams, module ownership, dependency boundaries, layering, runtime topology, data flows, packaging/deployment).
5. `04-existing-stack.md` — complete inventory of languages, runtimes, frameworks, UI libs, databases, ORMs, auth providers, infra, build/CI, third-party APIs, exact versions, plus the **Legacy Anti-Patterns, Bandaids & Git-History Hotspots** table from Phase 1.
6. `05-tech-specs/` — `README.md` plus one focused file per major subsystem or feature detailing data flows, algorithms, caching, queues/jobs, webhooks, external integrations, error handling, edge cases, and hidden business rules with `file:line` citations.
7. `06-state-machines.md` — document both explicit and implicit state machines (status enums, boolean flag combinations, multi-step UI/payment/auth flows, async jobs). Include Mermaid `stateDiagram-v2` diagrams, transition tables (Event, Guard, Action, Next State), invariants, and illegal-state analysis. Selectively recommend TLA+ model checking or property-based testing for the 1–2 highest-risk stateful subsystems (skip simple CRUD).

### Phase 4: Probe the User on Target Architecture & Stack

Read `references/probe-and-research-guide.md` and interview the user before making any target architecture decisions.

1. Map target decisions as a **design tree** and work it in **rounds**.
2. In each round, ask only the current **frontier** (questions whose prerequisites are settled). Number every question, give a concrete recommended answer, and word it so "yes" accepts the recommendation.
3. Never ask the user for facts you can observe in the repo or look up in documentation. Reserve questions strictly for decisions, constraints, and priorities.
4. Continue for as many rounds as needed until the frontier is empty: parity bar, target backend/runtime, data/storage, frontend/UI direction, auth/identity, packaging/hosting, scale/compliance, team constraints, NFR/SLA targets, and non-goals.

### Phase 5: Research Before Committing

Before locking any target architecture or stack choice:

1. Verify current official documentation, stable versions, maintenance status, and licensing for every proposed core dependency. Never commit from stale training memory.
2. Check compatibility across the chosen stack (runtime + framework + ORM + auth + UI library + deployment target) and identify known migration pitfalls from the existing stack.
3. If research reveals a risk, incompatibility, or superior option, present the evidence and trade-offs to the user and resolve it before proceeding.

### Phase 6: Shared Understanding, Optional UI Mockups & Sign-Off

1. Play back the full rebuild plan in plain words ("in my own words"): app scope, parity bar, intentional changes or cuts, target architecture and stack, UI/UX direction, data/auth migration approach, NFR/SLA targets, and top risks.
2. If the migration changes UI/UX or introduces a new frontend stack, offer to generate self-contained interactive HTML mockups under `docs/reverse-engineering/mockups/` for core user flows so the user can visually align before any production code is written.
3. Wait for explicit user sign-off on the shared understanding. Do not silently assume unresolved branches.
4. **Finalize `02-software-spec.md`:** Replace every `provisional` / `TBD` *target* NFR, target constraint, and acceptance criterion with the signed-off values from the interview. Keep measured legacy baselines and observed legacy constraints intact and clearly labeled — never overwrite them with interview targets.
5. Write `07-target-architecture-and-stack.md` including verified stack table, target C4 architecture, ADRs, rejected alternatives, and day-one Inverted Pyramid guardrails (types, lints, CI gates) to bake into the new repo.

### Phase 7: Migration Plan, Parity Matrix & Quality Gate

1. Write `08-migration-and-parity-plan.md` using `references/document-templates.md` and `references/verification-and-parity.md`:
   - **Feature-Parity & Traceability Matrix** mapping every feature, UI screen, API operation, data entity, and edge case in the FSD to its target component and verification check.
   - **Data & Auth Migration Strategy** (schema mapping, cutover/downtime strategy, password/session/token migration).
   - **Behavioral Oracle & Differential Verification Plan** (using the legacy app and `oracle/` fixtures to prove parity).
   - **Adversarial & Fault-Injection Scenarios** for critical flows (network failures, race conditions, malformed inputs, partial writes, duplicate events).
   - **Risk Register, Open Questions & Assumptions, and Phased Migration Roadmap**.
2. Write `docs/reverse-engineering/INDEX.md` with the feature map, runnable legacy drive command, document index, and agent reading order.
3. Run the **Final Quality Gate** before handing off:
   - [ ] An actual codebase in context was verified and read before Phase 1.
   - [ ] Zero framework/library/language leaks in `01-functional-spec.md`.
   - [ ] Every feature in `01-functional-spec.md` has a row in the Feature-Parity Matrix in `08-migration-and-parity-plan.md`.
   - [ ] Every claim carries `file:line`, git SHA, or runtime evidence (or is marked `unknown`).
   - [ ] Oracle fixtures under `oracle/` are redacted (no live tokens, password hashes, or real PII).
   - [ ] All legacy bandaids/suppressions from `04-existing-stack.md` have a target root-cause resolution.
   - [ ] Implicit state machines are documented with invariants and illegal-state checks in `06-state-machines.md`.
   - [ ] Target NFRs/constraints in `02-software-spec.md` are finalized (no remaining `provisional`/`TBD` target rows after sign-off); observed legacy baselines/constraints remain intact.
   - [ ] All target stack choices in `07-target-architecture-and-stack.md` were verified via current docs and explicitly signed off by the user.
   - [ ] Every file linked from `INDEX.md` exists and is non-empty.
