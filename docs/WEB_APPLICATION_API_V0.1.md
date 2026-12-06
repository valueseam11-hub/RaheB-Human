# RaheB Human Web Application & API v0.1

## Implemented
- Responsive public website and interactive workspace at /app.
- FastAPI API and SQLite development persistence.
- Short-lived synthetic-only guest sessions; no public account registration.
- Owner-scoped representative records, synthetic knowledge fixtures, owner approval, deterministic task drafts, human review/rejection and hash-linked evidence events.
- API health/config/legal status, demo session lifecycle, login/logout/me, representatives, knowledge, tasks and evidence.
- Dockerfile and Docker Compose.

## Safety gates
- Account registration remains disabled until the approved service agreement and privacy notice are supplied.
- Real personal/employer/client knowledge ingestion remains disabled. The interactive app only offers built-in server-side synthetic fixtures or owner-entered synthetic-only sample text.
- Representatives are DRAFT; no authority or model runtime is enabled.
- Draft creation is deterministic, uses synthetic fixtures only and invokes no AI model.
- Human draft approval does not trigger an external action.
- Guest demo data is tied to a short-lived synthetic user. Ending the demo session deletes that owner’s records; expired demo records are cleaned up when a subsequent demo session is created. Session expiry blocks access but is not itself an immediate deletion job.

## Run locally
Python 3.11+:
    python -m venv .venv
    . .venv/bin/activate
    pip install -r requirements.txt
    uvicorn raheb_human.api.app:app --reload

Open http://127.0.0.1:8000 and /app. API docs: /api/docs.

Docker:
    docker compose up --build

Set a strong RAHEB_SESSION_PEPPER and RAHEB_COOKIE_SECURE=1 behind HTTPS before deployment.

## Production gaps
This remains an application foundation, not a production service. Implemented foundations include versioned checksum-verified migrations, a separate restricted PostgreSQL runtime role, forced row-level security on representative, knowledge, task, evidence and consent records, transaction-local owner context, keyed session-token digests, Argon2id password hashing with legacy PBKDF2 upgrade, and persistent login rate limits. These controls have automated CI coverage, including cross-tenant PostgreSQL checks. They do not complete production readiness. Remaining release gates include approved legal documents and a complete consent lifecycle; email verification and account recovery; MFA/passkeys; independent adversarial review of RLS, session and organisation boundaries; organisation tenant model and dual authority; secure CV quarantine and malware scanning; subscription billing and entitlement reconciliation; backup restoration drills; monitoring and incident response; retention/export/deletion; signed audit anchoring; CSP and full security-header review; dependency pinning and vulnerability management; and independent security assessment.

Workspace and API responses are marked private/no-store; production responses include HSTS. The temporary synthetic preview stores custom sample text submitted by the visitor, so the UI must clearly instruct visitors not to enter personal, employer, client or real financial data. Session expiry blocks access; explicit end-session deletes demo records, while expiry cleanup runs when a later demo session is created.\n\nSQLite is not encrypted at rest. Hash chaining is not a digital signature, independent witness or proof of truth. The API does not call an LLM, execute tools or perform real-world actions.

## Career Intelligence Lab preview

The workspace at `/app` includes a fourth, browser-local Career Intelligence Lab. It accepts a current role, an owner-defined career direction, a professional narrative, role requirements and candidate-entered evidence. It pairs requirement and evidence lines by position to create a working map. Unmatched requirements are labelled `NOT YET EVIDENCED`, not as missing ability. It generates no candidate score, hiring prediction or claim of verification.

The panel provides a checklist of questions for employers about AI-use rules, assessment methods, human review, candidate-data handling and accommodations. Career-panel fields are handled in the browser only; they are not submitted to FastAPI, stored in SQLite, or disclosed to employers. The existing synthetic representative demo remains separate and uses only server-side synthetic fixtures.

This is a UI prototype, not live job search, role matching, résumé generation, verified evidence storage or application submission. Users should not enter sensitive personal, employer or client data. Before turning this into an authenticated persistent career profile, implement purpose-specific consent, owner export/correction/deletion, tenant isolation, retention controls, security review and evidence provenance.
