# RaheB Human — Production Readiness Audit and January 2027 Controlled Launch Contract

**Audit date:** 6 December 2026  
**Audited ref:** `main` at `afdd3251470102ed9afd57604d81d90a64e6a426`  
**Release intent:** controlled, individual-first pilot in January 2027  
**Status:** NOT APPROVED for live personal, employer or client data; NOT APPROVED for public registration or autonomous/external actions.

This document records a source-level review of the current `main` branch. It is a release-control document, not a certification or independent penetration test. It supersedes no applied migration and makes no production configuration changes.

## 1. Executive decision

RaheB Human has a useful, functioning synthetic preview and a credible human-ownership product boundary. The current deployed service is still a **controlled reference/demo**, not a production professional identity or employment platform.

The January objective should be split into two explicit outcomes:

1. **1 January mission launch:** publish the mission, product explanation, controlled-preview invitation and partner-interest pathway.
2. **January controlled pilot:** admit a small, invited cohort only after the applicable identity, privacy, tenant-isolation, operational and security gates below have passed.

Do not equate a successful deployment, a green CI run, a synthetic demo journey or a healthy database connection with production readiness.

## 2. Product invariants that must not weaken

- The human owns the professional representative, identity, approved knowledge and disclosure choices.
- The representative is visibly identified as AI; it must not imply the owner personally performed work the AI performed.
- An organisation receives no ownership of a person's representative or personal knowledge.
- Owner authority and, where applicable, organisation authority are separate, scoped, expiring and revocable.
- Missing, uncertain, expired, mismatched or revoked authority means HOLD.
- Human review is not the same as permission to execute an external side effect.
- No employee replaceability score, automated redundancy selection, candidate ranking or automated rejection.
- Personal career evidence is private by default; employer disclosure is explicit, selective and revocable.
- Evidence integrity is not proof that a claim is true, independently verified or causally established.

## 3. Source-level findings

The following were checked against the files on the audited commit.

| Area | Verified current state | Release consequence |
|---|---|---|
| Public application | FastAPI serves the public site and `/app`; the app module explicitly labels itself a development reference, not production-hardened. | Treat the public deployment as a reference preview. |
| Authentication | Password login, opaque HTTP-only session cookies, Argon2id when available, PBKDF2 legacy verification, 12-hour session lifetime, logout and password-reset primitives exist. | Identity proofing, verified email, MFA/passkeys, recovery hardening and session lifecycle review remain release gates. |
| Registration | `/api/auth/register` returns 403; public registration is disabled. | Keep disabled until legal documents and controls are reviewed. |
| Demo | Synthetic guest sessions are short-lived; the demo uses fixed synthetic fixtures and deterministic task drafts. | Keep demo isolated and clearly labelled. Add abuse/rate controls to session creation and lifecycle endpoints. |
| Knowledge/task processing | Live personal knowledge ingestion and real task processing are rejected for non-demo accounts. No model is invoked and no external action is executed by the demo task flow. | Do not advertise live professional AI execution as available. |
| Database | PostgreSQL runtime connection and separate migration connection are supported; production startup requires both and refuses silent SQLite fallback. | Verify deployed health and migration state from the live service; code inspection alone does not prove configuration. |
| Tenant RLS | Migrations 003/004 use `current_setting('raheb.owner_id', true)` in policies. The application sets this custom setting transaction-locally after session authentication. | **Critical design limitation:** a custom GUC is settable by the same runtime database role. It helps catch accidental missing owner filters, but it is not an independent boundary against arbitrary SQL executed with that role. Do not claim adversarial tenant isolation until redesigned and tested. |
| Runtime DB role | Migration 003 checks the runtime role is neither superuser nor BYPASSRLS. | Also verify it is not table owner, has no role escalation, and has only required grants in the actual production database. |
| Evidence | Application records a SHA-256 hash-linked event chain and serializes PostgreSQL appends with a transaction-scoped advisory lock. | This detects some alterations relative to the stored chain; it is not an independently signed or externally anchored audit record. |
| Browser security | Same-origin guard, SameSite strict cookies, no-store workspace/API responses and several security headers are present. | Complete CSP, dependency, cookie, CSRF, origin/proxy and browser security review. |
| Recovery/email | Password-reset token and encrypted outbox primitives exist; delivery requires configured SMTP and a dedicated encryption key. | Do not deploy the worker until configuration, secret rotation, delivery, retry, redaction and end-to-end tests are verified. |
| Operations | A pre-release PostgreSQL backup exists, but restore has not been demonstrated. | A successful restore exercise, monitoring, alerting and incident runbook are mandatory before live data. |
| Legal/privacy | Legal status endpoint reports whether the agreement and privacy notice are present; account creation is disabled. | Obtain jurisdiction-specific legal/privacy review and publish approved documents before registration or real data. |

### Critical tenant-isolation explanation

The policy shape in migrations 003 and 004 is equivalent to:

```sql
owner_id = NULLIF(current_setting('raheb.owner_id', true), '')
```

The application uses `set_config('raheb.owner_id', owner_id, true)` in a transaction. The transaction-local setting avoids leaking context across reused connections, but PostgreSQL custom settings can also be changed by a session using that database role. Therefore the policy is not a trusted identity oracle. A compromised runtime credential or arbitrary SQL path could set another owner's context.

Required response:
1. Do not edit migrations already applied in production.
2. Design a forward-only tenant isolation change with a documented attacker model.
3. Evaluate whether the first pilot can safely remain single-user/no employer tenant, while a stronger isolation model is independently reviewed.
4. Add adversarial PostgreSQL integration tests using the exact restricted runtime role. Test missing context, forged context, owner substitution, direct table access, joins, foreign-key paths, concurrent requests and pooled/reused connections.
5. Have an independent reviewer assess the design and test evidence before live multi-tenant data is enabled.

RLS may remain a useful defence-in-depth control, but the release must not describe this custom-GUC pattern as protection against a hostile or compromised runtime role.

## 4. Blocking release gates

### P0 — must pass before any live personal or employer data

- [ ] Tenant isolation design reviewed and adversarial PostgreSQL tests pass using the real restricted runtime role.
- [ ] Authentication owner identity is server-derived on every protected route; account recovery and session revocation are tested.
- [ ] MFA/passkeys or a documented risk-approved alternative is implemented for accounts holding sensitive professional data.
- [ ] Approved Terms of Service, Privacy Notice, retention schedule, deletion process and data-subject request process are published and reviewed for each launch jurisdiction.
- [ ] Data minimisation, encryption in transit/at rest, secret handling, backup access and key rotation are documented and verified.
- [ ] Backup restoration is rehearsed into an isolated target; recovery time and recovery point are recorded.
- [ ] Production monitoring, alerting, security event review, incident response and escalation ownership are in place.
- [ ] Independent application/security review is complete; all critical/high findings are closed or explicitly accepted by the accountable owner.
- [ ] A production data-flow map and subprocessor/provider inventory are complete.
- [ ] Account deletion, consent withdrawal and data export are tested end-to-end.

### P1 — required before any employer-enabled pilot

- [ ] Organisation identity and authorised representative verification.
- [ ] Separate owner and organisation approvals; bounded purpose, data scope, action scope, expiry, revocation and review.
- [ ] Owner-visible disclosure of each field/evidence item shared with an organisation.
- [ ] Employer access cannot reveal private career notes, personal knowledge or private transition-support entries.
- [ ] No candidate scoring, automated ranking, automated rejection or employee replaceability assessment.
- [ ] Human review and appeal/escalation paths are defined for any consequential workflow.
- [ ] Pilot agreement explains that RaheB Human does not guarantee employment or placement.

### P2 — required before AI execution or document uploads

- [ ] Isolated model gateway with provider/data-retention controls, prompt-injection boundaries and model/version provenance.
- [ ] Side-effect boundary checks authority immediately before execution; one-time output-bound approval and revocation race tests pass.
- [ ] Tool credentials are brokered, least-privilege, scoped and revocable; no secrets enter model context.
- [ ] Private upload quarantine, type/signature validation, size limits, malware scanning, isolated parsing and owner correction/approval.
- [ ] DLP, retention/deletion, object-storage access control and audit coverage verified.
- [ ] External actions remain disabled until this gate is independently passed.

## 5. Safe January product scope

### What may be launched first

- Public mission and product explanation.
- Synthetic-only interactive preview, clearly labelled as a demonstration.
- Individual professional profile and representative concept walkthrough using synthetic or manually entered non-sensitive demonstration data only.
- Owner-directed career evidence mapping in the browser, with no candidate score and no employer disclosure.
- Human Capability Continuity calculator as an estimate/discussion aid, never an employee performance or redundancy score.
- Employer/partner interest form that collects only minimal contact details after privacy notice and secure handling are approved; otherwise use a non-collecting contact channel.

### What must remain off

- Open public account registration until legal/privacy and account security gates pass.
- Real CV, identity-document, employer, customer or client uploads.
- Production knowledge memory for real user data.
- Live model execution, autonomous agents, external connectors and side effects.
- Employer search over private individual profiles, automated candidate scoring or hiring recommendations.
- Any claim that RaheB Human has verified a person's competence unless independent evidence and verification process support that exact claim.

## 6. Pilot strategy

Recommended operating model: **individual-first, employer-enabled**.

- Start with a small invited cohort in one primary jurisdiction and one home-market learning cohort; do not open all countries at once.
- UAE is a plausible first international market because public GenAI adoption is high, but this is not evidence of employer demand or a substitute for UAE privacy/legal review.
- Nigeria provides a relevant home-market cohort and local feedback loop; do not assume the product is ready for Nigerian personal data merely because the company is based there.
- Validate Singapore and UK as follow-on partner/pilot markets after local privacy, employment and data-transfer reviews.
- Recruit employers as listening and bounded-workflow partners, not as owners of worker representatives.
- Measure activation, owner control comprehension, useful work completed, human review time, task quality, trust, deletion/withdrawal success and employer repeat interest. Do not optimise for automated replacement.

Suggested initial cohort size is 20–50 invited individuals, only if P0 controls pass. This is a planning range, not a public promise.

## 7. January release sequence

| Window | Engineering/product objective | Exit evidence |
|---|---|---|
| 6–10 Dec | Reconcile architecture, threat model and production claims; tenant-isolation design decision. | Approved gap register and explicit go/no-go boundary. |
| 11–17 Dec | Identity/session hardening; tenant isolation implementation/test plan; operational controls. | Passing tests and reviewed design, not just code completion. |
| 18–22 Dec | Owner-controlled professional profile and evidence disclosure boundaries; privacy/legal documents. | End-to-end owner control and approved legal copy. |
| 23–27 Dec | Independent security review, restore rehearsal, abuse tests and user acceptance. | No open critical/high blockers. |
| 28–31 Dec | Freeze, release rehearsal, synthetic-only public preview and incident drill. | Signed release checklist and rollback plan. |
| 1 Jan 2027 | Mission launch and invitation/waitlist. | Publicly accurate product claims; no premature live-data activation. |
| January 2027 | Controlled cohort expansion only after P0/P1 gates. | Cohort metrics, incident review and explicit expansion decision. |

## 8. Required operational evidence

For every release candidate, retain:
- exact Git commit and build/deployment identifiers;
- CI results for that commit;
- migration state and checksum verification;
- backup and restore exercise record;
- security review findings and disposition;
- privacy/legal approval record;
- synthetic acceptance test results;
- release owner, rollback decision and incident contact.

## 9. Public promise

Suggested promise:

> **Your future still has a place.**  
> AI is changing work. RaheB Human is being built so people can carry their experience, skills and professional identity into that change—with ownership, choice and human authority at the centre.

Do not promise a job, guaranteed income, verified employability, universal employer access or protection from redundancy.

## 10. Immediate engineering priorities

1. Resolve the tenant-isolation design limitation before treating PostgreSQL RLS as a production security boundary.
2. Reconcile stale `docs/THREAT_MODEL.md` statements with the implemented authentication, database and security-header code, while preserving genuine gaps.
3. Add an explicit production readiness test suite for configuration, auth/session controls, owner scoping and forbidden capabilities.
4. Add abuse/rate controls and observability for synthetic demo lifecycle endpoints.
5. Keep the production service on the known-good commit until reviewed changes pass CI and are deliberately released.

**Release rule:** if any P0 gate is incomplete, launch the mission and synthetic preview only. Do not enable live personal data, employer access or autonomous actions.
