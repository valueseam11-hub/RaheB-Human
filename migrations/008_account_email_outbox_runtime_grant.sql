-- PostgreSQL-only runtime access for the durable mail worker.
GRANT SELECT, INSERT, UPDATE ON account_email_outbox TO raheb_runtime;
