# Running the Codebase, Behavioral Oracle & Parity Verification

Static code reading misses runtime truth: environment defaults, middleware ordering, serialization quirks, implicit state transitions, and real UI states. Sections 1–2 are for the runtime operator, section 3 for analysts and the state-machine author, sections 2 and 4 for the migration-plan author.

---

## 1. Safely Running the Legacy Codebase (Phase 2)

1. **Inspect Before Executing:** Read `README`, `package.json`, `Makefile`, `docker-compose.yml`, `.env.example`, and CI workflows to find the official build, seed, test, and start commands.
2. **Isolate & Protect:**
   - Run against local/ephemeral databases, temp data directories, and non-default ports when possible.
   - Never connect to production databases, live payment gateways, or external write APIs.
   - Verify whether any "dry-run" or "dev" mode still makes outbound network calls before trusting it.
3. **Create a Doctor Check & Runnable Drive Command:**
   - **Doctor check:** One read-only command confirming the app is up, migrated, seeded, and serving the right build.
   - **Drive command:** One command (or short script in `oracle/`) that boots the app cleanly from scratch and exercises at least one real user flow. Record both in `.work/notes/runtime.md`; they are published in `INDEX.md` so rebuild agents have "hands and eyes".
4. **Probe Ambiguities:**
   - Run the existing test suite and record pass/fail counts and coverage gaps.
   - Exercise real API endpoints, CLI commands, or UI screens to confirm response payloads, status codes, validation errors, headers/cookies, and DB side effects.
   - Inspect the live schema (migrations + actual tables/indexes/constraints).
5. **Label Evidence Honestly:**
   - `verified (runtime)`: Directly observed from running the app or tests.
   - `inferred (static)`: Read from source code without runtime execution.
   - `unknown`: Could not be verified (state why, and list it in your notes under Open questions).
6. **Clean Up Without Deleting Proof:** Tear down only processes you started (by PID, never `pkill` by generic name) and keep redacted oracle artifacts under `docs/reverse-engineering/oracle/`.

---

## 2. Building the Behavioral Oracle (Differential Parity)

Treat the running legacy application as a **golden behavioral oracle** (the same pattern behind high-assurance cross-language migrations):

1. **Capture Domain-Matched Proof Artifacts** under `docs/reverse-engineering/oracle/`:
   - **APIs / Services:** Golden request/response JSON fixtures covering happy paths, boundary values, pagination/sorting, auth failures, and error shapes.
   - **CLI / Pipelines / Compilers:** Golden input files + exact stdout, stderr, exit codes, and output files.
   - **Web / Desktop UI:** Key user-flow screenshots (or DOM/accessibility snapshots) across empty, loading, error, and populated states.
   - **Data Transformations:** Input DB state -> action -> expected output DB state snapshots.
2. **Redact Before Persisting (Hard Rule):** Before writing any fixture, snapshot, or screenshot into `oracle/` (and before any commit/handoff), scrub secrets and personal data:
   - Replace session cookies, bearer tokens, API keys, refresh tokens, CSRF tokens, and password hashes with stable placeholders (e.g. `REDACTED_SESSION`, `REDACTED_TOKEN`).
   - Strip or syntheticize PII (emails, names, phone numbers, addresses, payment details) while preserving shape and validation-relevant structure.
   - Prefer seeded synthetic accounts over real user data. Never commit production dumps or live credentials.
   - Note redaction conventions in `oracle/README.md` so the differential harness knows which fields are intentionally placeholder.
3. **Save Outputs, Not Just Scripts:** Commit-ready results belong next to the script that made them. A rebuild team may not be able to run the legacy app, so an oracle that must be regenerated is not an oracle.
4. **Baselines:** Record accessibility results per screen and timings for the slowest interactions at a realistic data size, with the machine and method. Parity targets such as "no slower than today" cannot be checked without them.
5. **One Compare Command:** It replays the journey against a build given by path or URL, normalises volatile fields, compares outputs with the golden files, and exits non-zero on any difference outside the allowlist. Keep the allowlist in a file under `oracle/`: it starts with volatile fields only, and the migration plan adds the intentional changes.
6. **Define the Differential Harness Plan** in `08-migration-and-parity-plan.md`:
   - Specify how the rebuild agent will replay the same inputs against both the legacy oracle (or captured golden fixtures) and the new implementation.
   - Document an explicit **Intentional Diff Allowlist** (e.g., timestamps, generated UUIDs, fixed legacy bug responses, modernized UI copy) so every unexpected diff fails the gate loudly.
7. **Prove Gates Can Fail:** Every parity check or contract test must be verified to fail when behavior regresses (never trust a check you have not seen fail). Run the compare command against the unmodified app (it passes) and against a deliberately altered output (it fails).

---

## 3. Hunting Implicit State Machines & Invariants

Most migration bugs hide in **implicit state machines** spread across booleans, status columns, and UI flags.

1. **Where to Look:**
   - Entities with `status`/`stage`/`state` enums combined with booleans (`isVerified`, `isCancelled`, `isLocked`, `retryCount`, `deletedAt`).
   - Multi-step UI flows (onboarding, checkout, wizards, optimistic updates, offline sync).
   - Auth/session lifecycles (login, MFA, refresh, revocation, password reset).
   - Async jobs, webhooks, retries, idempotency keys, and distributed locks.
2. **Extract Formal Structure:**
   - List every reachable state, event, guard condition, side effect, and terminal state.
   - Write each invariant as one falsifiable sentence (e.g., "A cancelled order can never transition back to paid or trigger a second refund").
   - Flag illegal states that the legacy code fails to prevent so the target stack makes them unrepresentable via types and DB constraints.
3. **Selective Formal Verification & Property-Based Testing:**
   - **Skip simple CRUD** where types, lints, and integration tests are cheaper.
   - For the **1–2 highest-risk stateful subsystems** (billing, sync, auth, concurrency, core algorithms), recommend TLA+ model checking (for concurrency/ordering invariants) or property-based testing/fuzzing (for data/algorithm invariants) in `06-state-machines.md`, and verify legacy bugs *before* migrating them.

---

## 4. Adversarial & Fault-Injection Scenarios

Include concrete hostile test cases in `08-migration-and-parity-plan.md` for every critical flow:

- **Concurrency & Races:** Simultaneous writes to the same resource, double-click/duplicate submissions, out-of-order webhook delivery, duplicate event replay (idempotency).
- **Partial Failures:** Downstream API timeout mid-workflow, DB commit succeeding while external notification fails, worker crash mid-job.
- **Hostile & Boundary Inputs:** Empty/null/huge payloads, Unicode/timezone/DST boundaries, negative/zero/overflow amounts, SQL/XSS/path-traversal payloads, malformed JSON.
- **Auth & Tenant Abuse:** Expired/revoked tokens, horizontal privilege escalation (Tenant A accessing Tenant B IDs), role downgrade mid-session, CSRF/replay attempts.
