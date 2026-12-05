# Production Foundation and Commercial Product Architecture v0.1

Status: Proposed implementation contract  
Date: 2026-12-05  
Scope: RaheB Human only

## 1. Product boundary

RaheB Human is a Personal Professional Representative platform. A person owns a versioned AI representative grounded only in knowledge the person has approved. Organisations may discover, invite, employ or contract the person and may separately authorise the representative to assist within a bounded workplace scope. The organisation does not acquire ownership of the representative or the person's personal knowledge.

The platform is not a general-purpose agent orchestrator, HR surveillance product, employee ranking system, recruitment decision engine, or unrestricted autonomous worker.

The invariant is: **no valid authority, no execution**. Admission is not execution. A model must never grant itself authority. Consequential employment, financial, legal, safety, identity, or rights-affecting decisions remain human-owned.

## 2. Current implementation status (verified against main)

The README and current API describe a controlled architecture reference and synthetic-only web demo, not a production platform.

Implemented in the web/API reference:
- FastAPI application and SQLite/PostgreSQL connection selection.
- Synthetic guest sessions and synthetic fixtures.
- Representative draft creation.
- Synthetic knowledge submission and owner approval.
- Deterministic task-draft preparation and human review.
- Owner-filtered API reads and a hash-linked evidence trail.
- Explicit restrictions on public registration, personal knowledge ingestion, model calls and external actions.

Not yet implemented as production capabilities:
- Versioned database migrations and a supported upgrade/rollback process.
- PostgreSQL row-level security and tested cross-tenant isolation.
- Production-grade identity proofing, email verification, recovery, MFA/passkeys and session lifecycle.
- A real CV/document ingestion and malware-quarantine pipeline.
- Production knowledge storage, encryption/key management, retention and deletion workflows.
- Commercial subscription billing, entitlement enforcement and reconciliation.
- Organisation identity, professional discovery, invitations and engagement contracts.
- A model gateway and any authorised external execution runtime.
- Operational incident response, backup restoration exercises and independent security assessment.

The existing API module still labels itself a development reference. This must not be represented as production-hardened.

## 3. Architecture layers and ownership

### 3.1 Identity
Separate identities and records are required for:
- Human owner.
- Personal Professional Representative (PPR), with immutable owner binding and version history.
- Organisation / tenant.
- Organisation workforce user and role.
- Engagement between an organisation and a human professional.
- A scoped authorisation issued by the human owner and, where required, separately by the organisation.

A representative is not a user account, employee, legal person, or transferable organisation asset.

### 3.2 Professional profile and CV conversion
CV upload and guided profile entry converge into the same draft profile pipeline:
1. Receive a file into private quarantine; enforce size and allowlisted media types.
2. Verify file signature, parse in an isolated worker, scan for malware, and reject malformed or encrypted files unless explicitly supported.
3. Preserve original file digest, source, upload time, parser version and extraction provenance.
4. Extract claims into a draft; do not silently convert claims into verified facts.
5. Show every extracted field to the owner for correction, rejection or approval.
6. Store only approved, purpose-scoped knowledge as representative knowledge.
7. Keep qualifications as self-reported, document-supported, corroborated, verified, disputed or unknown; never imply independent verification without evidence.

The original CV is not automatically public or discoverable. The owner chooses each field and evidence item that can be shared.

### 3.3 Knowledge and representative lifecycle
Every knowledge source must carry owner, representative, source reference, content digest, version, purpose, data scope, consent reference, evidence status, created/reviewed timestamps and lifecycle state. New versions remain pending until owner approval. Withdrawal must make a source unavailable to future retrieval and be recorded as an event.

Representative activation requires current owner identity, applicable processing consent, current approved knowledge, a current authority contract, disclosure and capability evidence. Pause/revoke must invalidate outstanding approvals and prevent new admission.

### 3.4 Authority and execution
Authority is separate from model output and separate from subscription entitlements. Each grant is purpose-bound, resource-scoped, action-scoped, time-bounded, versioned and revocable. For organisation work, the owner's grant and organisation's grant are independent requirements.

High-impact approval binds to the exact owner, representative version, task digest, requested action, resource scope, authority version, expiry and one-time nonce. Approval must be consumed atomically. Authority is rechecked immediately before every external side effect. Missing, stale, disputed or unavailable authority produces HOLD. The first commercial release remains prepare/review only; external execution is a later, separately assessed release.

### 3.5 Evidence
Evidence records must be append-only at the application boundary, transactionally sequenced per owner, and protected against concurrent writers. Hash linkage detects alteration but does not prove truth, source authenticity, time or independent attestation. Independent witnessing/signing is a separate future control, not a marketing claim.

## 4. Production foundation release gates

### Gate A — PostgreSQL and migrations
- Introduce a migration framework with ordered, immutable migration identifiers and checksums.
- Apply migrations through a dedicated migration role; runtime application role must not own schema or have DDL privileges.
- Use explicit PostgreSQL-native schema definitions; remove runtime SQL string rewriting as the long-term schema strategy.
- Add database constraints, foreign keys and indexes for tenant/owner relationships.
- Use transaction-safe evidence sequence allocation and serialize concurrent chain append operations per owner.
- Verify backup creation and a successful restore into an isolated environment.
- Test upgrade from the current schema and failure recovery. Never run destructive migrations automatically on application startup.

### Gate B — tenant isolation
- Add PostgreSQL RLS to every owner/tenant-owned table.
- Use a non-owner, non-BYPASSRLS runtime role and force RLS where supported.
- Set tenant/owner context transaction-locally after authentication; do not trust caller-supplied owner IDs.
- Test two-owner and two-organisation isolation for reads, inserts, updates, deletes, joins and background jobs.
- Ensure connection pooling cannot leak tenant context between requests.
- Application predicates remain as defence in depth; they do not replace RLS.

### Gate C — identity and sessions
- Use a reviewed password-hashing scheme (prefer Argon2id) or passkeys; do not invent a password scheme.
- Store only keyed digests of opaque session tokens using a dedicated secret; use constant-time comparisons where applicable.
- Require secure, HttpOnly, SameSite cookies, CSRF protections, rotation after authentication/privilege changes, expiry, revocation and bounded concurrent sessions.
- Add email verification, recovery with one-time expiring tokens, login throttling, credential-stuffing controls and MFA/passkey support.
- Do not enable public registration until legal documents and account lifecycle tests are approved.
- Fail closed in production when required secrets, HTTPS cookie settings, database role or legal configuration are absent.

### Gate D — legal and consent
- Publish reviewed Terms/Service Agreement, Privacy Notice, data processing terms and organisation engagement terms.
- Record document version and digest, purpose, scope, affirmative action, timestamp and withdrawal.
- Separate service processing consent, persistent knowledge consent, public discovery consent and organisation-specific sharing consent.
- Consent withdrawal must stop future processing and initiate a documented retention/deletion workflow, subject to lawful retention requirements.
- Do not infer legal compliance from the existence of a checkbox.

## 5. Commercial product architecture

### Member journey
1. Public visitor chooses “Join as a Professional” or “I'm an Organisation”.
2. Member creates an account, verifies email and accepts current legal terms.
3. Member creates a professional profile using CV upload or guided entry.
4. Member reviews every extracted or entered claim and chooses what remains private.
5. Member creates a PPR draft, approves its knowledge and sets its disclosure and permissions.
6. Member previews and tests using synthetic or explicitly consented data.
7. Member selects a membership plan; payment changes commercial entitlements only, never authority.
8. Member may opt into professional discovery, control profile visibility and respond to organisation invitations.
9. Member can pause the representative, revoke an engagement, export their data and close the account.

### Organisation journey
1. Organisation creates an account and verifies its authorised representatives.
2. Organisation defines a role, project or workflow need.
3. Organisation discovers only professionals who explicitly opted into the relevant visibility.
4. Organisation reviews owner-approved profile information and disclosed representative capabilities.
5. Organisation sends an invitation; the human accepts, declines or negotiates.
6. The parties agree employment/contract terms outside or through a clearly scoped engagement workflow.
7. The human separately authorises any representative participation; organisation authority is separately issued.
8. Work is supervised, recorded and revocable. The organisation cannot edit the owner's personal knowledge or take ownership of the PPR.

RaheB must not rank people by inferred employability, generate employee replaceability scores or make hiring/employment decisions. Discovery filters should be transparent and based on explicit, owner-controlled profile fields.

### Membership and billing
- Initial plan concepts: Free Member, Professional, Premium and Organisation.
- Pricing, billing cadence, limits and benefits remain commercial hypotheses until validated.
- Subscription state controls product entitlements (e.g. storage quota, representative count, workflow features), not identity, consent, authority or permission to execute.
- Use a payment provider with signed webhook verification, idempotent event processing, reconciliation, refunds, cancellation and failed-payment handling.
- Never store raw card data.
- A paid subscription cannot override revoked consent, owner authority, organisation authority or safety holds.

## 6. First commercial wedge

Start with one bounded professional workflow: financial operations and reconciliation preparation. The initial product should:
- Ingest only approved, scoped source material.
- Prepare reconciliation checklists, variance summaries and exception drafts.
- Cite source records and show uncertainty/missing evidence.
- Require human review before any communication, ledger change or financial action.
- Measure preparation time, review time, correction/rework and outcome quality.
- Avoid claiming autonomous accounting, audit certification or financial decision-making.

## 7. Non-goals for the next release

Do not build:
- A generic agent builder or orchestration layer.
- A social network or open CV marketplace before consent and privacy controls exist.
- Employee surveillance, productivity scoring, replaceability scoring or automated hiring.
- Unrestricted browser/computer access for representatives.
- Autonomous payment, hiring, firing, contract acceptance or financial posting.
- Automatic publication of uploaded CV data.
- Billing-driven authority escalation.

## 8. Definition of production readiness

A release is not production-ready merely because CI passes or Railway reports healthy. The release must have:
- Versioned schema migrations, least-privilege database roles and verified restore.
- Demonstrated tenant isolation under adversarial tests.
- Secure identity, session, recovery and consent lifecycle.
- Tested upload quarantine and data deletion/retention.
- Rate limits, security headers, CSRF/origin controls, secrets management and dependency scanning.
- Structured logs, metrics, alerting, incident runbooks and operational ownership.
- Privacy and legal review for launch jurisdictions.
- Independent penetration/security review before live sensitive data or external actions.
- A controlled pilot with explicit user consent, support and rollback.

Until all relevant gates pass, keep public registration, real CV uploads, real personal knowledge ingestion and external actions disabled. Synthetic demo mode must remain clearly labelled.
