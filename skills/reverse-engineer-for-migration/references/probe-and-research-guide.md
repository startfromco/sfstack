# User Probing & Pre-Commitment Research Guide

Never guess the user's target architecture or tech stack. Interview the user systematically until every decision branch is settled, verify every proposed technology against current documentation before committing, and confirm shared understanding before finalizing `07-target-architecture-and-stack.md`.

Section 1 and 2 are for preparing and running the interview, section 3 for researchers, section 4 for the playback.

---

## 1. Design-Tree Interview Protocol

Model the target architecture decisions as a **design tree** where settled answers unlock downstream questions. Work the tree in **rounds**:

1. **Ask only the current frontier** — questions whose prerequisites are already answered. Do not ask downstream questions that depend on an unanswered question in the same round.
2. **Never ask for facts you can look up.** The interview preparer settles these from the repo, manifests or public docs first. Reserve questions strictly for human decisions, priorities, and constraints.
3. **Format every question cleanly:**
   - Number each question (`Q1`, `Q2`, ...).
   - Provide a concise, concrete **recommended answer** grounded in what you observed in the codebase.
   - Word each question so answering "yes" accepts your recommendation.
4. **Wait for answers**, update the tree, and ask the next frontier round. Repeat until the frontier is empty — no silent assumptions left behind.

### Example Question Format

```markdown
**Q1 — Migration Strategy & Parity Bar:** Should we target strict 100% behavioral parity for all existing features (fixing legacy bugs/bandaids noted in `04-existing-stack.md`), or are there legacy features we should intentionally drop or redesign?

-> Recommended: Target 100% parity on all active user-facing features, fix the documented legacy bandaids at the root cause, and list any low-value/deprecated features to confirm cuts.
```

---

## 2. Mandatory Decision Branches to Cover

Ensure every branch below is either explicitly answered by the user or confirmed as "use recommended default":

1. **Scope, Parity Bar & Rollout Strategy**
   - Strict 100% parity vs. intentional cuts/upgrades?
   - Green-field clean rebuild + cutover vs. strangler-fig / incremental migration alongside the legacy app?
   - Downtime tolerance during data cutover (zero-downtime dual-write vs. maintenance window)?
2. **Target Runtime & Backend Architecture**
   - Preferred language, runtime, and backend framework (e.g., TypeScript/Bun/Node, Go, Rust, Python, JVM)?
   - Architecture style: modular monolith vs. microservices vs. serverless/edge?
   - API style: REST/OpenAPI, RPC/tRPC, GraphQL, gRPC? Backwards-compatibility requirements for existing API consumers?
   - Background jobs, queues, cron, and real-time transport (WebSockets/SSE)?
3. **Target Data & Storage Layer**
   - Primary database engine and ORM/query builder?
   - Caching, search, and blob/file storage choices?
   - Data migration constraints (volume, PII/residency, historical data retention)?
4. **Target Frontend & UI/UX Direction**
   - Target surfaces (web, mobile, desktop, CLI) and frontend framework/styling/component system?
   - Keep existing UI layout/flows identical, or modernize UX while preserving functional parity?
   - Accessibility, offline, and browser/device support bar?
5. **Authentication, Authorization & Multi-Tenancy**
   - Keep existing identity provider/sessions or migrate to a new auth provider/scheme?
   - Password hash migration tolerance (seamless re-hash on login vs. forced password reset)?
6. **Packaging, Hosting, CI/CD & Observability**
   - Target hosting/deployment platform (cloud provider, containers, PaaS, self-hosted binary, app store)?
   - Observability stack (logs, metrics, traces, error tracking)?
7. **NFR / SLA Targets (vs. Measured Legacy Baselines)**
   - Performance/latency budgets (p50/p95/p99, payload limits, cold-start, concurrency) — keep, raise, or relax relative to measured baselines in `02-software-spec.md`?
   - Reliability targets (error budgets, RPO/RTO, idempotency expectations)?
   - Security targets (encryption in transit/at rest, secret management, session security, CSRF/XSS/SSRF/injection defenses, dependency hygiene) — keep legacy bar, raise, or change?
   - Observability targets (structured logging, metrics, distributed tracing, health/readiness, audit trails, error tracking) beyond the packaging/hosting stack choice?
   - Compliance/privacy bar (SOC2, GDPR, HIPAA, data residency) and any new obligations beyond what the legacy app already enforces?
   - Scale/limit targets (users, requests/sec, data growth) for the rebuild's first shipping milestone?
8. **Team, Ecosystem & Non-Functional Constraints**
   - Team language/framework familiarity, open-source license restrictions, cost/budget ceilings?
   - Explicit **non-goals** (what must NOT be built in v1 of the rebuild).

---

## 3. Pre-Commitment Research Protocol (Mandatory)

Before locking ANY target technology into `07-target-architecture-and-stack.md`, verify it against live, current sources (official docs, release notes, package registries, GitHub repos):

- [ ] **Current Stable Version & Maintenance Health:** Confirm the latest stable release, active maintenance, and whether any major breaking version is imminent or deprecated.
- [ ] **Stack Compatibility Matrix:** Verify that the chosen runtime, framework, ORM/DB driver, auth library, UI kit, and deployment target work together cleanly without experimental workarounds.
- [ ] **Migration Pitfalls:** Check known gotchas migrating *from* the legacy stack *to* the target stack (e.g., ORM schema mapping differences, password hashing algorithms, WebSocket/streaming limits on serverless hosts, timezone/decimal precision differences).
- [ ] **Licensing & Vendor Lock-In:** Verify licenses (MIT/Apache vs. AGPL/BSL/proprietary) match the user's constraints.
- [ ] **Surface Trade-Offs Early:** If research uncovers a conflict or a clearly stronger alternative, bring the evidence back to the user in a follow-up question round before committing.

---

## 4. Shared Understanding Playback & Optional UI Mockups

When the interview frontier is empty and research is complete:

1. **Play Back "In Your Own Words":** Summarize the entire rebuild plan in plain, jargon-free language:
   - What the app does and which features are in/out of scope.
   - The approved target stack and architecture (with verified versions).
   - Signed-off NFR/SLA targets (performance, reliability, security, observability, compliance, scale) versus measured legacy baselines.
   - How data, auth, and legacy bandaids will be handled.
   - How 100% parity will be verified (oracle + tests).
   - Top 3–5 risks and open questions.
2. **Optional Interactive HTML Mockups (Speedpainting):** If the rebuild changes the UI stack or modernizes the UX, offer to generate self-contained HTML mockups under `docs/reverse-engineering/mockups/` covering the 2–4 core user flows (including empty, loading, error, and populated states) so the user can click through and align visually before writing production code.
3. **Explicit Sign-Off:** Ask the user to confirm shared understanding (or flag corrections) before finalizing target NFRs in `02-software-spec.md`, then `07-target-architecture-and-stack.md` and `08-migration-and-parity-plan.md`.
