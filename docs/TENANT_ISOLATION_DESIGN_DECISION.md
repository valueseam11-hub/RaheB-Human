# Tenant isolation design note — current runtime context

**Status:** Security blocker / design decision required  
**Date:** 6 December 2026

## Finding

The current migrations 003 and 004 scope owner rows using:

    owner_id = NULLIF(current_setting('raheb.owner_id', true), '')

The FastAPI adapter sets this transaction-locally after session authentication. Transaction-local scope reduces accidental context leakage across pooled connections. It does not authenticate the setting: the same restricted runtime database role can set a PostgreSQL custom GUC itself.

The existing PostgreSQL tests prove isolation when the application sets the intended context and when context is missing. They do not prove isolation against a caller that can issue arbitrary SQL using the runtime role.

A new integration test intentionally demonstrates the current gap: an owner-A scoped connection changes raheb.owner_id to owner B and reads owner B's representative. This is a regression target, not an accepted security control.

## Design options

### Option A — database-enforced signed tenant context

The application authenticates the session, obtains a tenant identity from server-side records, and passes a short-lived signed context to PostgreSQL. RLS policies call a database verifier that checks the signature against a secret unavailable to the runtime role. The signing key must be stored outside ordinary table access (for example, a tightly permissioned database-side secret mechanism or a separate signing service).

Required properties:
- Runtime role cannot read or change the verification key.
- Runtime role cannot replace the verifier function or its owner.
- Verifier uses a fixed, reviewed algorithm and canonical encoding.
- Signature binds tenant ID, issue time, expiry, audience/database, and nonce or request identifier.
- Policies fail closed on missing, malformed, expired, or invalid signatures.
- Function execution privileges, schema ownership, search_path, SECURITY DEFINER, function replacement, and role inheritance are reviewed.
- Replaying a valid context is considered explicitly; expiry and request/transaction binding limit the replay window.
- Tests use the actual restricted runtime role, not a table owner or superuser.

A signature alone does not prevent replay and must not be described as doing so. A compromised application process that can call the signer can still request signatures for arbitrary IDs unless the signer independently verifies identity or only accepts authenticated opaque session references.

### Option B — isolated database identities

Use a distinct database identity and connection pool per tenant, with no runtime ability to assume another tenant's role. This can make the database identity itself the boundary, but introduces role/connection-pool lifecycle, scale, operational and migration complexity. Verify that the runtime principal cannot SET ROLE, inherit, or otherwise assume another tenant's identity.

### Option C — separate database per cohort/tenant

For the first live pilot, isolate each cohort or customer in its own database/instance and use one scoped application deployment per cohort where necessary. This is operationally heavier but reduces cross-tenant blast radius while the shared multi-tenant design is reviewed. It does not remove the need for authentication, least privilege, backups and access controls.

## Recommendation for January

Do not rush a cryptographic custom-GUC patch into production. Keep the current public synthetic preview unchanged. For any first live pilot, prefer a deliberately isolated, small cohort (separate database or deployment) until an independent reviewer accepts the shared-tenant model.

In parallel, prototype Option A or B in a disposable PostgreSQL 16 CI service. Do not create or apply a production migration until:
1. The trust model and threat assumptions are documented.
2. Runtime, migration, verifier and signer privileges are proven with pg_roles, has_function_privilege, schema ownership and grants.
3. Tests demonstrate forged GUC, arbitrary SQL, role switching, function replacement, missing/expired signature, replay, connection reuse, concurrent requests and cross-tenant read/write denial.
4. The exact migration is forward-only, checksum tested, backup/restore rehearsed, and independently reviewed.

## Release rule

Until the test that currently demonstrates GUC forgery is changed to assert denial and passes against PostgreSQL 16 with the real restricted role, do not accept shared multi-tenant live personal, employer or client data.
