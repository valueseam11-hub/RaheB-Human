# Threat Model — RaheB Human

Status: Release-readiness baseline v0.2  
Date: 2026-12-06  
Scope: RaheB Human web/API reference and proposed January 2027 controlled launch

## 1. Product security boundary

RaheB Human is an owner-controlled professional AI representative. The human owner controls representative identity, approved knowledge, disclosure, sharing, consent and authority. An organisation may receive only information and permissions explicitly authorised for a defined engagement. The representative is not an employer-owned worker, hiring decision engine or unrestricted agent.

**No valid identity, consent, authority and capability evidence means HOLD.** Admission is not execution. The currently deployed synthetic workspace does not invoke a model or perform external actions. Do not infer production readiness from a successful demo journey or deployment.

## 2. Assets

- Human account identity, credentials, sessions and recovery channels.
- Professional profile, owner-approved knowledge and evidence of qualifications or work.
- Representative identity, versions, authority contracts, consent and revocation state.
- Employer/client information and engagement permissions.
- Approval records, task drafts, audit events and evidence-chain metadata.
- Database credentials, encryption keys, email credentials, deployment configuration and backups.

## 3. Trust boundaries

- Browser ↔ public web/API service.
- Human owner ↔ platform identity and recovery service.
- Owner data ↔ organisation/employer data.
- Application runtime ↔ PostgreSQL and migration owner.
- Model/provider ↔ RaheB policy and authority control plane (future integration).
- Retrieved documents, emails, websites and model outputs ↔ trusted policy/configuration.
- Representative ↔ any future external tool or side effect.
- Platform operator ↔ owner-controlled consent and authority.

Treat uploaded/retrieved documents, emails, model outputs, browser input and external services as untrusted. None may alter identity, policy, consent, authority or permissions.

## 4. Controls currently evidenced in the repository

The following are implementation observations, not an independent security certification:

- Password hashing uses Argon2id when installed, with PBKDF2 verification compatibility.
- Session tokens are opaque random values stored as keyed digests; cookies are HttpOnly and SameSite=Strict, with Secure required by production startup configuration.
- Login attempts are rate-limited using persistent account/network buckets.
- Password-reset tokens are designed for one-time use; email delivery requires separately configured encrypted outbox and authenticated STARTTLS SMTP.
- Public account registration, non-demo personal knowledge ingestion, model calls and external actions are disabled in the current application.
- State-changing requests apply Origin/Fetch Metadata checks; security headers and private no-store caching are applied.
- Runtime and migration DSNs are separated by configuration; production startup requires a restricted runtime DSN.
- PostgreSQL owner-scoped tables have RLS policies and FORCE RLS in migrations 003/004.
- Evidence records are hash-linked and append-only protections exist in database migrations; application hash linkage is not an independent signature or proof of truth.
- Synthetic preview data can be ended/deleted through the demo session workflow.

These controls require fresh CI, integration and adversarial validation against the exact release commit and production configuration.

## 5. Critical and high-priority risks

| ID | Risk | Current assessment | Required release treatment |
|---|---|---|---|
| R-01 | Tenant isolation bypass through caller-settable PostgreSQL custom GUC | Critical. Policies trust current_setting('raheb.owner_id'); the runtime DB role can set this custom setting itself. Transaction-local use prevents accidental leakage but does not make the value an independently trusted identity boundary. | Do not accept live multi-tenant personal/employer data. Design a trusted identity-to-tenant DB boundary, then test cross-tenant SELECT/INSERT/UPDATE/DELETE and arbitrary-SQL threat scenarios using the actual runtime role. |
| R-02 | Application identity and ownership | High. Account/session identity exists, but route-level DB context and RLS need end-to-end proof, including every route and background process. | Build route-to-DB identity matrix; ensure owner ID always comes from authenticated server-side identity; negative tests for missing, expired, revoked and substituted identities. |
| R-03 | Production service description and scope claims | High. API module still labels itself a development reference; architecture docs describe a synthetic reference, not a production platform. | Keep honest product labels and public feature boundaries; do not advertise live AI execution, verified credentials, job placement or employer integrations. |
| R-04 | Recovery and account lifecycle | High. Password-reset outbox exists but worker delivery is separately configured; MFA/passkeys, verification and full session lifecycle require validation. | Keep public registration closed until legal review, end-to-end recovery, email verification and account/session controls are accepted. |
| R-05 | Personal file/CV ingestion | High. No complete quarantine, isolated parser, malware scan, owner approval, retention/deletion or key-management pipeline is established. | Keep uploads disabled. Offer guided profile entry only after authenticated private storage and consent controls are ready. |
| R-06 | Evidence authenticity | High. Hash linkage detects some database alterations but is not a signature, independent witness, secure timestamp or truth guarantee. | Label evidence accurately. Do not present browser demo attestations or local hash chains as cryptographic proof. |
| R-07 | Backup recovery | High. A backup exists, but restoration has not been exercised. | Perform isolated restore test, measure RPO/RTO and document recovery procedure before live data. |
| R-08 | Operations and incident response | High. Monitoring, alerting, incident roles, breach response, dependency patching and on-call runbooks require verification. | Add service health/alert checks, incident playbook, secret rotation and deployment rollback rehearsal. |
| R-09 | Employment fairness and misuse | High. Professional evidence and future employer discovery could be repurposed for screening, surveillance or worker ranking. | No automated hiring/rejection, employee ranking, replaceability score or employer access without owner-controlled disclosure and purpose limits. |
| R-10 | AI authority and external actions | Critical for any future execution. Current web demo does not invoke models or execute actions; policy prototypes do not equal distributed production enforcement. | Keep model and external action adapters disabled until durable revocation, exact-output approvals, two-key authority and side-effect-boundary enforcement pass adversarial tests. |

## 6. Required threat scenarios and tests

1. Cross-tenant access: owner A cannot read, infer, update or delete owner B's records through any API route, SQL path, background worker or alternate transaction.
2. Caller-controlled context: a compromised runtime connection cannot impersonate another owner by setting a session/custom GUC or manipulating request fields.
3. Session theft/replay: expired, logged-out, reset, disabled and rotated sessions are rejected; tokens never appear in logs or analytics.
4. CSRF/origin spoofing: state-changing requests reject cross-site requests and malformed/mismatched origins behind the actual Railway proxy.
5. Rate-limit bypass: account and network limits remain effective across workers/restarts and do not trust spoofed forwarding headers.
6. Recovery abuse: reset requests do not disclose account existence; tokens are short-lived, single-use, invalidated on reset and absent from logs.
7. Consent withdrawal: withdrawal prevents future access/sharing and has a defined effect on existing copies and queued work.
8. Representative revocation: pause/revoke invalidates pending approvals and is checked at the final side-effect boundary.
9. Evidence tampering: updates, deletes, reorder, truncation, replay and concurrent append attempts are detected or rejected; clearly distinguish integrity from truth.
10. Data lifecycle: owner export, correction, deletion, backup expiry and processor deletion are documented and tested.
11. Prompt injection: retrieved content cannot grant authority, change system policy, disclose other owners' data or trigger actions.
12. Employment misuse: employer interfaces cannot rank, reject, monitor or infer replaceability; owner approval is required for each disclosure.

## 7. Release rules

- Synthetic-only preview may remain public while the controls and disclosures are accurate.
- No real personal, employer or client data until tenant isolation, authentication, consent, retention/deletion, backups, privacy/legal review and independent security review are accepted.
- No public registration until approved terms, privacy notice, account verification, recovery and support operations are live.
- No CV/document upload until quarantine, parser isolation, malware scanning, owner review, access controls and deletion are verified.
- No model invocation or external actions until policy enforcement is durable, independently tested and revocable at the side-effect boundary.
- No employer hiring/termination or employment-impacting decisions by automated systems.
- No claim of verified skills, accredited credential, guaranteed employment or job placement without independent evidence and real operating capability.

## 8. Release decision

A January 2027 public mission announcement and synthetic product preview can be separated from a live-data beta. A controlled individual pilot is permissible only after its own scope-specific security, privacy and operational gates pass. If critical tenant isolation or identity controls remain unresolved, launch only the synthetic preview and waitlist; do not collect sensitive personal or employer data.

This document is a threat model and release gate, not a penetration-test report or certification.
