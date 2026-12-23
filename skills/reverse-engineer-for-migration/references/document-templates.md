# Document Templates & Checklists

Use these compact, high-signal templates for every file under `docs/reverse-engineering/`. Prefer tables, Mermaid diagrams, and machine-checkable criteria over walls of prose. Cite `path/from/repo/root:line` or runtime observations on every factual claim; `01-functional-spec/` links to tech spec sections instead.

Read only the section for the document you own. Sections: `INDEX.md`, `01-functional-spec/`, `02`, `03`, `04`, `05-tech-specs/`, `06`, `07`, `08`.

---

## `INDEX.md`

```markdown
# Reverse-Engineering & Migration Pack — <App Name>

- **Source Repo / Commit:** `<repo-or-path>` @ `<git-sha>`
- **Status:** Draft | User-Signed-Off
- **Legacy Drive Command:** `<single command to boot & verify locally, or exact blocker>`
- **Doctor Check:** `<read-only health/readiness command>`

## Document Map

| File | Mode | Purpose | Load When... |
| --- | --- | --- | --- |
| `01-functional-spec/` | Tech-Agnostic Reference | Exhaustive features, UI, API, data, auth, packaging | Designing or verifying a feature: its `README.md` plus that one `F-XX` file |
| `02-software-spec.md` | Requirements | System FRs, NFRs, interfaces, acceptance criteria | Setting performance, security, or SLA targets |
| `03-architecture.md` | Current How | C4/component boundaries, runtime topology, data flows | Understanding how the legacy app is structured |
| `04-existing-stack.md` | Current Inventory | Stack, versions, third-party deps, bandaids & git hotspots | Avoiding legacy traps & planning replacements |
| `05-tech-specs/` | Deep Dive | Per-subsystem algorithms, queues, integrations, edge cases | Implementing a specific subsystem |
| `06-state-machines.md` | Domain Model | Explicit & implicit statecharts, guards, invariants | Modeling stateful workflows or formal checks |
| `07-target-architecture-and-stack.md` | Target Design | Approved stack, target C4, ADRs, day-one guardrails | Scaffolding or coding the new application |
| `08-migration-and-parity-plan.md` | Execution & Proof | Parity matrix, data/auth migration, oracle, adversarial tests | Planning slices, migrating data, proving parity |

## Feature Entry-Point Map

| Feature ID | Feature Name | Primary UI / CLI Surface | Backend Entry Point | Tech Spec | Parity Status |
| --- | --- | --- | --- | --- | --- |
| F-01 | ... | `path/to/view` | `path/to/handler` | `05-tech-specs/...` | Planned |
```

---

## `01-functional-spec/` (Functional Specification Document — Strictly Technology-Agnostic)

**Hard Rule — Zero Tech Leaks:** Do not name programming languages, frameworks, UI libraries, database products, ORMs, cloud vendors, or package names anywhere in this folder. Describe behavior, contracts, data semantics, and user interactions purely in domain terms so any coding agent can rebuild the app in any target stack.

### `01-functional-spec/README.md`

```markdown
# Functional Specification Document (FSD) — <App Name>

## 1. System Purpose & Actors
- **Product Summary:** One paragraph describing what the application does for its users.
- **Actors & Roles:** Table of actor types (anonymous, standard user, admin, background scheduler, external webhook sender) and their capabilities.

## 2. Authentication, Authorization & Trust Boundaries
- **Identity & Sign-In Flows:** Registration, sign-in, MFA, password reset, invite flows, SSO/federated login, session lifetime, logout, token/session revocation.
- **Authorization Matrix:** Role/permission table per resource and action (Create, Read, Update, Delete, Admin).
- **Multi-Tenancy & Isolation Rules:** Tenant scoping invariants (e.g., "User in Org A can never read or mutate Org B resources").
- **Trust Boundaries:** Which inputs are untrusted, rate limits, abuse protections, audit logging requirements.

## 3. Domain Data Model (Technology-Agnostic)
For each conceptual entity:
- **Entity Name & Purpose**
- **Attributes:** Name, semantic type (e.g., UUID, non-empty string max 120 chars, UTC timestamp, integer cents, enum values), required/optional, default, uniqueness/constraints.
- **Relationships & Cardinality:** 1:1, 1:N, M:N, cascade/soft-delete rules.
- **Retention, Privacy & Invariants:** PII classification, retention period, deletion semantics, cross-field invariants.

## 4. Feature Index
| ID | Feature | User Goal | File |
| --- | --- | --- | --- |

## 5. Packaging, Configuration & Distribution (Technology-Agnostic)
- **Deliverable Artifacts:** Web app, desktop app, mobile app, CLI binary, background worker, public API, SDK, etc.
- **Runtime Configuration:** Logical configuration knobs (without vendor-specific env var formats unless contractually external).
- **Operational Modes:** Offline support, single-tenant vs. multi-tenant, self-hosted vs. managed.
```

### `01-functional-spec/F-XX-<feature>.md` (one per feature)

```markdown
# F-XX: <Feature Name>
- **Evidence:** <the one label that fits the feature as a whole, first on this line: `verified (runtime)`, `inferred (static)` or `unknown`>, then any parts that differ and why, with links to the `../05-tech-specs/` sections that hold the source citations
- **User Goal & Business Rules:** Numbered, falsifiable rules governing this feature.
- **User Interface (Screens, Components & Interactions):**
  - Screens/views and navigation entry points.
  - Layout regions, interactive controls, form fields, client-side validation rules.
  - All UI states: loading, empty, populated, validation error, network error, permission denied, optimistic/pending.
  - Keyboard, accessibility (focus order, labels, announcements), and responsive breakpoints/behaviors.
- **Backend Operations (Technology-Agnostic Contracts):**
  - Operation name, trigger (user action, schedule, external event), auth requirement.
  - Inputs (fields, semantic types, validation constraints).
  - Outputs (success payload semantics, pagination/sorting/filtering semantics).
  - Error cases (condition -> user-visible outcome and semantic error category: invalid input, unauthenticated, forbidden, not found, conflict, rate limited, unavailable).
  - Side effects (emails, webhooks, audit entries, background jobs, state transitions).
- **Data Read / Written:** Conceptual entities and invariants enforced.
- **Edge Cases & Acceptance Criteria:** Concrete Given/When/Then scenarios.

```

**Tech-Leak Self-Audit:** `scripts/pack.py check` scans this folder for the names in `.work/tech-terms.txt`. Also read for leaks a word list misses, such as framework concepts described without naming the framework.

---

## `02-software-spec.md` (Software Specification Document)

```markdown
# Software Specification Document (SSD) — <App Name>

## 1. Functional Requirements Summary
- Table mapping Requirement ID (`FR-01`, ...) -> Feature ID (`F-XX`) -> Priority (Must/Should/Could) -> Verification Method (Oracle / E2E / Contract / Formal).

## 2. Non-Functional Requirements (NFRs)
For each NFR, record **Measured Legacy Baseline** (observed or inferred) separately from **Target Requirement**. Leave Target as `TBD (after sign-off)` until the user has signed off.
- **Performance & Latency:** p50/p95/p99, payload limits, cold-start/startup budgets, concurrency (baseline vs. target).
- **Reliability & Availability:** Error budgets, idempotency, retry/backoff, graceful degradation, backup/RPO/RTO.
- **Security:** Encryption in transit/at rest, secret management, CSRF/XSS/SSRF/injection defenses, session security, dependency hygiene.
- **Observability:** Structured logging, metrics, distributed tracing, health/readiness endpoints, audit trails.
- **Compliance & Privacy:** GDPR/CCPA/SOC2/HIPAA constraints, data residency, PII redaction, right-to-erasure.
- **Scalability & Limits:** Expected users, requests/sec, data growth, multi-region or multi-tenant scaling limits.

## 3. External Interfaces & Contracts
- Inbound/outbound APIs, webhooks, file import/export formats, third-party SaaS integrations, hardware/OS interfaces.

## 4. System Constraints & Acceptance Criteria
Separate observed facts from rebuild decisions:
- **Observed Constraints (legacy):** Operational, legal, contractual, or technical constraints evidenced in the codebase, configs, or runtime. Keep these intact when target values are filled in.
- **Target Constraints & Acceptance Criteria:** Rebuild-era budgets, SLAs, and release sign-off criteria. Write `TBD (after sign-off)` until the user has signed off, then replace only these target rows.
```

---

## `03-architecture.md` (Current Application Architecture)

```markdown
# Current Application Architecture — <App Name>

## 1. Context & Container View (Mermaid C4 / Flowchart)
- Diagram showing users, frontend/clients, API/services, workers, databases, caches, queues, and external third-party systems.

## 2. Module & Layering Map
- Directory/module ownership table: Path -> Responsibility -> Public Interface -> Allowed Dependencies -> Observed Boundary Violations.

## 3. Runtime Topology & Request Lifecycles
- End-to-end trace of 2–4 core flows (e.g., Auth request, primary write path, async job/webhook path) with exact `file:line` references.

## 4. Data & Event Flows
- How state moves across UI store, API, DB, cache, queues, and external services.

## 5. Build, Packaging & Deployment Architecture
- Current build pipeline, artifact outputs, container/hosting setup, environment promotion, and secrets injection.
```

---

## `04-existing-stack.md` (Existing Stack & Legacy Debt Inventory)

```markdown
# Existing Tech Stack & Legacy Debt — <App Name>

## 1. Stack Inventory
| Layer | Technology | Version | Evidence (`file:line`) | Notes / Quirks |
| --- | --- | --- | --- | --- |
| Language & Runtime | ... | ... | ... | ... |
| Frontend / UI | ... | ... | ... | ... |
| Backend / API | ... | ... | ... | ... |
| Database & ORM | ... | ... | ... | ... |
| Cache / Queue / Search | ... | ... | ... | ... |
| Auth & Identity | ... | ... | ... | ... |
| Third-Party Services | ... | ... | ... | ... |
| Build, Packaging & CI | ... | ... | ... | ... |
| Testing & Tooling | ... | ... | ... | ... |

## 2. Legacy Anti-Patterns, Bandaids & Git-History Hotspots
*Purpose: Prevent the rebuild from copying legacy workarounds into the new stack.*

Leave "Target Fix in Rebuild" as `TBD (after sign-off)` until `07` exists; "Root Cause" is filled in now.

| ID | Category | Location (`file:line` or Commit) | Observed Band-Aid / Failure Mode | Root Cause | Target Fix in Rebuild |
| --- | --- | --- | --- | --- | --- |
| DEBT-01 | Type/Lint Suppression | `src/...:42` | `@ts-ignore` hiding nullable union | Missing boundary validation | Parse at API boundary with strict schema |
| DEBT-02 | Git Revert Hotspot | `commit abc1234` | Reverted twice due to race condition | Unserialized state transition | Explicit state machine + DB transaction |
```

---

## `05-tech-specs/` (Deep Per-Subsystem Technical Specifications)

`05-tech-specs/README.md` indexes the files: slice, purpose, features covered. There is one file per slice, and it holds the source evidence for the whole pack. Each follows:

```markdown
# Tech Spec: <Subsystem / Feature Name>

- **Purpose:** One sentence (feature IDs are mapped in `README.md`, because they are assigned after this file is written)
- **Source Files:** List of exact files and key symbols
- **Evidence Status:** `verified (runtime)` | `inferred (static)` | `unknown` (for `unknown`, state why, and list it in your notes under Open questions)

## 1. Detailed Data Flow & Sequence
- Mermaid `sequenceDiagram` or numbered step flow with `file:line` citations.

## 2. Core Algorithms & Business Logic
- Exact formulas, sorting/ranking rules, state mutations, rounding/timezone/currency handling.

## 3. Caching, Queues & Background Jobs
- Cache keys, TTLs, invalidation triggers, job retry/idempotency/DLQ behavior.

## 4. External Integrations & Webhooks
- Endpoints, auth mechanisms, payload shapes, signature verification, rate limits, failure fallbacks.

## 5. Error Handling, Edge Cases & Hidden Rules
- Implicit rules discovered from code, tests, or git history (each stated as a falsifiable sentence with `file:line`).
```

---

## `06-state-machines.md` (State Machines & Invariants)

```markdown
# State Machines & Domain Invariants — <App Name>

## 1. Discovery Summary
Table of every explicit and implicit state machine found (entity lifecycles, auth/session, billing/orders, multi-step UI wizards, async jobs, sync engines):
| ID | Subject | Explicit or Implicit? | Source (`file:line`) | Risk Level | Recommended Verification |
| --- | --- | --- | --- | --- | --- |

## 2. State Machine Specifications
Repeat for each state machine (`SM-01`, ...):

### SM-XX: <Name>
- **Source Evidence:** Exact files/fields (e.g., `status` enum + `isLocked` + `retryCount` booleans).
- **Statechart:** Mermaid `stateDiagram-v2` showing valid states, initial/terminal states, and transitions.
- **Transition Table:**
  | From State | Event | Guard Condition | Side Effects / Action | To State |
  | --- | --- | --- | --- | --- |
- **Invariants (Must Always Hold):** Numbered falsifiable statements.
- **Illegal States & Legacy Bugs Found:** Impossible or broken combinations currently representable in the legacy code (e.g., `paid = true` while `status = "cancelled"`).
- **Target Encoding:** `TBD (after sign-off)` until `07` exists. Then: how the target stack makes illegal states unrepresentable (discriminated unions, DB check constraints, explicit reducer/statechart).

## 3. Selective Formal Verification & Property-Testing Candidates
- Identify the **1–2 highest-risk stateful subsystems** (skip simple CRUD) where TLA+ model checking or property-based testing will catch race conditions or invariant violations before migration.
```

---

## `07-target-architecture-and-stack.md` (Target Architecture & Stack)

```markdown
# Target Architecture & Stack — <App Name>

- **User Sign-Off:** Confirmed on `<YYYY-MM-DD>` after interview + research.

## 1. Approved Target Stack (Verified Against Current Docs)
| Layer | Legacy Choice | Target Choice | Verified Version | Rationale | Verified Docs / Source |
| --- | --- | --- | --- | --- | --- |

## 2. Target Application Architecture
- Mermaid C4/component diagram, module boundaries, layering rules, runtime topology, and packaging/deployment model.

## 3. UI/UX Direction
- Visual/interaction parity vs. intentional modernization, responsive/a11y targets, link to `mockups/` if generated.

## 4. Architecture Decision Records (ADRs)
For each major choice: Context -> Decision -> Alternatives Rejected -> Trade-offs & Migration Pitfalls.

## 5. Day-One Inverted Pyramid Guardrails
Mechanical checks to configure in the new repo *before* feature implementation begins:
- **Layer 1 (Architecture/APIs):** Strict domain types, boundary parsers, module import boundaries.
- **Layer 2 (Static Analysis/CI):** Typechecker strictness, banned suppressions, custom lint rules, schema drift checks.
- **Layer 3 (Verification):** Contract tests, differential oracle harness, selective property/TLA+ checks.
```

---

## `08-migration-and-parity-plan.md` (Migration, Parity & Verification Plan)

```markdown
# Migration, Parity & Verification Plan — <App Name>

## 1. Feature-Parity & Traceability Matrix
*Every feature in `.work/features.tsv` MUST have a row here, one ID per row. Under each feature, add a row (`F-01.1`, `F-01.2`, ...) for every screen, operation, stored entity and edge case in its spec, so nothing is lost inside a feature marked done.*
| Feature ID | Feature / Sub-Feature | Legacy Surface | Target Component / Route | Parity Mode (Exact / Improved / Cut) | Oracle / Verification Check |
| --- | --- | --- | --- | --- | --- |

## 2. Data & Auth Migration Strategy
- Entity-by-entity schema mapping (legacy table/collection -> target table/collection).
- Transformation rules, backfill scripts, idempotency, and cutover/downtime plan (big-bang vs. dual-write/strangler).
- Auth migration: password hash compatibility (re-hash on login vs. reset), session/JWT cutover, OAuth/SSO redirect updates.

## 3. Behavioral Oracle & Differential Testing Plan
- How to run the legacy app and target app side-by-side against `oracle/` golden fixtures and API/UI snapshots.
- Confirm fixtures are redacted (tokens/cookies/password hashes/PII → placeholders) and document placeholder conventions.
- Exact pass/fail thresholds and intentional diff allowlist.

## 4. Adversarial & Fault-Injection Test Matrix
| Flow | Fault / Hostile Scenario | Expected Target Behavior | Verification Method |
| --- | --- | --- | --- |
| ... | Network timeout / partial write / race condition / malformed input / duplicate webhook / expired token | ... | ... |

## 5. Risk Register, Open Questions & Assumptions
- High-risk migration areas with mitigations and owners.
- Explicit list of `unknown` items requiring human confirmation before coding.

## 6. Phased Migration Roadmap
- Small, verifiable vertical slices (Foundation & Guardrails -> Auth & Core Domain -> Feature Slices -> Data Cutover -> Parity Sign-Off). Each slice states its exact proof artifact before starting.
```
