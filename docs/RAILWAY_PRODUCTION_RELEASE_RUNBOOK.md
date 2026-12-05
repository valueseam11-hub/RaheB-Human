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
