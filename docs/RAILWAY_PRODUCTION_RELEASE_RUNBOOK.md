# Railway production release runbook

## Deployment shape

The FastAPI service serves the public website at `/`, static assets from `web/`, and the interactive workspace at `/app`. The current repository does not define a separate static-site service. Ship website and API together from the same tested GitHub commit; do not create a duplicate website service.

## Required release order

1. Confirm the release commit is on `main` and all required CI checks pass.
2. Take and verify a PostgreSQL backup before applying schema changes.
3. Provision the restricted PostgreSQL role `raheb_runtime` as a non-superuser, non-owner, and `NOBYPASSRLS`. Migration 003 deliberately refuses to proceed unless this role exists and passes privilege checks.
4. Set `RAHEB_RUNTIME_DATABASE_URL` on the web service to a connection string for that restricted role. Keep `DATABASE_URL` for the migration/schema-owner identity. Do not point both variables at the same unrestricted identity.
5. Run migrations with the schema-owner connection string, not the runtime connection string:

   ```sh
   python -m raheb_human.api.migrations
   ```

   Run from repository root with `DATABASE_URL` set to the migration-owner DSN. The command verifies checksums and applies pending migrations. Never run migrations as the web runtime role.
6. Verify migrations 001 through 008 are recorded and the runtime role has only required grants from migrations 003, 004, 006 and 008. Confirm RLS is forced on owner-scoped tables.
7. Verify web-service configuration includes `RAHEB_ENV=production`, `RAHEB_COOKIE_SECURE=1`, a high-entropy `RAHEB_SESSION_PEPPER`, `DATABASE_URL`, and `RAHEB_RUNTIME_DATABASE_URL`. Do not print secret values in logs or support tickets.
8. Deploy the web/API service from `main`; verify `/api/health`, `/`, and `/app` against the deployed commit.
9. Deploy the mail worker only after dedicated `RAHEB_MAIL_ENCRYPTION_KEY`, SMTP host, username, password, sender, and password-reset URL are configured. Use a separate process command: `python -m raheb_human.api.mail_worker`. Never run the worker inside the web process.
10. Test password reset end-to-end with a controlled test account and test mailbox. Confirm outbox payloads clear after delivery and bearer tokens never appear in logs.

## Safety boundaries

- Account registration remains disabled until approved legal terms and privacy notices are present and reviewed.
- Personal, employer, and client uploads remain disabled; use synthetic demo data only.
- The website/workspace is not a production autonomous agent. External actions remain disabled.
- Do not enable public registration, live CV ingestion, employer integrations, billing, or AI tool execution as part of this release.
- The website is a static frontend served by FastAPI; no independent static website deployment is defined in this repository.

## Rollback

If the app fails after deployment, roll back the web/API service to the previous successful deployment. Do not reverse or manually edit applied SQL migrations. Use a forward corrective migration if the schema must change. Keep the mail worker stopped until the API and database are healthy.

---

# January 2027 Controlled Launch Plan

Status: Proposed release contract — not a statement of completed readiness  
Date: 2026-12-06

## Launch objective

Launch RaheB Human as a human-owned professional AI representative that helps people preserve, explain and grow their professional contribution as AI changes work.

Public promise: **Your professional future remains yours. Your AI works under your identity, knowledge and authority — never instead of your ownership.**

The January launch is a product and mission launch. It must not imply that every country has been opened, jobs are guaranteed, employers are already partnered, credentials are accredited, or autonomous work execution is available.

## Launch model

Use an **individual-first, employer-enabled** model:

- Individuals own their professional identity, representative, knowledge, permissions and sharing choices.
- Employers may later invite a person into a defined engagement and request limited, purpose-specific collaboration.
- The individual decides what professional information to disclose and may withdraw future sharing.
- Employer access does not transfer ownership of a representative or private knowledge.
- Hiring, rejection, redundancy, promotion and other consequential employment decisions remain human decisions; the product must not score or rank workers for replaceability.

## Release tiers

### Tier 0 — Public mission and synthetic preview

Permitted when the public website, synthetic demo, disclosures, service monitoring and rollback are verified. The preview must clearly say it uses synthetic data, does not call a production AI model and does not execute external actions. A waitlist may collect only the minimum contact details after an approved privacy notice and consent flow are live.

### Tier 1 — Closed individual pilot

Requires authenticated owner accounts, verified email and recovery, approved terms/privacy notice, purpose-specific consent, tested owner data export/deletion, verified tenant isolation, backup restoration, monitoring/incident response, and an independent security review of the scoped system. Begin with manually invited participants and limited, non-sensitive profile information. No CV upload unless its own secure ingestion gates pass.

### Tier 2 — Employer-enabled pilot

Requires organisation identity and role controls, engagement agreements, owner-controlled disclosure, two-sided authorisation, data separation, access logs, expiry/revocation, misuse controls and independent testing. Do not enable automated candidate ranking or employment decisions.

### Tier 3 — AI execution and integrations

Out of scope for January unless separately built and independently reviewed. Requires a model gateway, trusted authority, durable revocation, exact-output approvals, scoped credentials, side-effect-boundary checks, prompt-injection controls, monitoring and tested emergency stop. Current demo is not this tier.

## Non-negotiable launch gates

| Gate | Acceptance evidence | Blocks |
|---|---|---|
| G-01 Tenant isolation | Actual PostgreSQL runtime-role adversarial tests prove cross-tenant reads and writes fail, including caller-settable context and arbitrary-SQL threat scenarios. | Any live multi-tenant data |
| G-02 Identity and sessions | Email verification, secure login, recovery, logout/revocation, expiry, rate limits and session invalidation pass end-to-end tests. | Public accounts |
| G-03 Legal and privacy | Approved service terms, privacy notice, lawful purpose, consent records, processor inventory, retention/deletion and support contact reviewed for launch jurisdictions. | Waitlist and personal data |
| G-04 Data lifecycle | Owner export, correction, deletion, backup retention and deletion propagation are tested and documented. | Personal data |
| G-05 Backup and recovery | Restore from a production-like backup in an isolated environment; record RPO/RTO and recovery steps. | Live data |
| G-06 Operations | Health monitoring, alert routing, incident playbook, secret rotation, dependency updates, deployment rollback and access review tested. | Closed pilot |
| G-07 Evidence claims | UI and documentation distinguish self-reported, documented, corroborated and verified evidence; hash linkage is not described as proof of truth or signature. | Professional evidence claims |
| G-08 Employment safeguards | No automated hiring/rejection, worker ranking, surveillance or replaceability scoring; owner approval controls every employer disclosure. | Employer pilot |
| G-09 AI/action boundary | Model and external-action paths remain disabled unless a separate execution safety review is passed. | AI execution |
| G-10 Independent review | Independent security review findings triaged; critical/high issues remediated or launch scope reduced. | Tier 1+ |

## Critical architecture issue to resolve first

The current PostgreSQL row-level security policies compare owner columns with a caller-settable custom PostgreSQL setting (`raheb.owner_id`). The application sets it transaction-locally after session authentication, which reduces accidental leakage, but a compromised runtime SQL session can set that custom setting itself. A non-superuser, non-BYPASSRLS role does not by itself make a freely settable custom GUC a trusted identity assertion.

Do not treat the current policy as a complete tenant security boundary. Before live multi-tenant data, design and independently test a trusted identity-to-tenant boundary. Evaluate protected database procedures with a non-forgeable authenticated context, isolated per-tenant database identities, or a deliberately scoped single-tenant pilot with no cross-tenant shared data. Do not patch applied migrations in place; use reviewed forward migrations and preserve rollback/recovery.

## Product scope for the first controlled release

Prioritise one coherent user outcome rather than launching every research module:

1. Owner-controlled professional identity and profile, with clear evidence status.
2. A representative draft that is visibly AI, not the human owner.
3. Owner-approved knowledge references and a transparent source trail.
4. Practical preparation for professional work, with human review and no external action.
5. A capability-continuity view that counts review, correction, exceptions and coordination as human work, not just time saved by AI.
6. Career direction and development actions grounded in the person's goals and attributable evidence.
7. Owner-controlled sharing preview; employer discovery remains a later gated capability.

Do not expose unfinished research modules as if they were integrated product features. The career mapper, capability calculator and visual attestation preview currently have important browser-local or synthetic-only limitations; label them accordingly.

## Country and region sequencing

Adoption figures are useful for market selection, but they are not proof of layoffs, buyer demand, legal readiness or willingness to pay. Select launch markets using a combination of AI familiarity, professional mobility, employer access, language, regulatory burden, partner availability and cost of customer support.

1. **United Arab Emirates** — strongest initial international market hypothesis because of high reported generative-AI use and a concentrated professional/employer ecosystem. Start with a small invited professional cohort and discovery conversations with workforce-development, finance-operations and responsible-AI partners. Do not claim UAE regulatory compliance until counsel reviews the actual data flows.
2. **Nigeria** — home-market and mission credibility, founder access and an important test of affordability, mobile usability and professional value. Begin with a small community cohort and transparent pricing experiments; do not assume high AI adoption or broad employer readiness.
3. **United Kingdom** — useful for responsible-employment, professional services and workforce-transition validation. Recruitment and employment data protections require careful legal review.
4. **Singapore** — strong AI familiarity and a useful regional test market, but enter through a defined partner or professional cohort rather than broad paid acquisition.
5. **Saudi Arabia** — partner-led expansion after the individual workflow is proven; local employer, training and data-protection relationships matter more than broad marketing.

This is a sequencing hypothesis, not a claim that these countries have the highest AI-related layoffs. AI adoption statistics measure usage, not job displacement. Avoid fear-based marketing or promises that RaheB Human can prevent redundancy or guarantee employment.

## December 2026 delivery sequence

- **6–9 Dec:** repository baseline, threat model reconciliation, production architecture decision, CI and release gates.
- **10–13 Dec:** resolve tenant isolation design; implement a forward-only migration and adversarial PostgreSQL tests only after the trust model is selected.
- **14–17 Dec:** identity/session lifecycle, account verification and recovery test plan; keep registration disabled until legal documents and email operations are ready.
- **18–21 Dec:** owner data lifecycle, consent and sharing controls; profile evidence states and transparent product labels.
- **22–24 Dec:** backup restore, monitoring, incident response, dependency/security review and operational rehearsal.
- **25–27 Dec:** independent security review and remediation; freeze feature scope.
- **28–30 Dec:** closed synthetic acceptance, release candidate, rollback rehearsal and public copy review.
- **31 Dec:** go/no-go based on evidence, not calendar pressure.
- **1 Jan 2027:** public mission announcement and synthetic preview if Tier 0 gates pass. Tier 1 starts only after its own gates pass.

If a critical gate is not passed, reduce scope rather than waive the gate.

## Success measures

- People who complete a professional profile and understand what is self-reported versus evidenced.
- Owners who create and configure a representative and can explain its limits.
- Meaningful professional tasks prepared with human review and no unauthorised action.
- Time saved net of human review, correction, exceptions and rework.
- Owner confidence in control, privacy and ability to revoke or delete.
- Verified employer invitations and paid pilot conversion, counted only when real.
- Learning progress and demonstrated human capability, not AI-generated competency scores.
- Security, privacy and support incidents; zero tolerance for cross-tenant disclosure.

Do not optimise for signups at the expense of trust or safe data handling.

## Public language

Preferred: “AI is changing work. Your experience, judgment and future still matter. RaheB Human helps you build a professional AI representative that remains under your ownership and authority.”

Avoid: “AI is firing everyone,” “we guarantee a new job,” “your AI will replace your job,” “verified professional” without verification, or “employers are already hiring through RaheB Human” without evidence.

## Go/no-go authority

The product owner must explicitly approve any change that enables public registration, live personal/employer/client data, CV uploads, employer access, model calls, external actions, billing or production database migrations. A successful CI run or deployed container is not approval for those changes.
