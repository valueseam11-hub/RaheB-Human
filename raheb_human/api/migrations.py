"""Versioned, checksum-verified database migrations.

SQLite development databases may be migrated automatically. PostgreSQL production
databases must be migrated explicitly with the module entry point; the web process
only verifies that the schema is current.
"""
from __future__ import annotations

import hashlib

from .app import APP_ROOT, DATABASE_URL, db, iso_now

MIGRATIONS_DIR = APP_ROOT / "migrations"


def _migration_files():
    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))


def apply_migrations() -> int:
    files = _migration_files()
    if not files:
        raise RuntimeError("No database migration files were found.")
    # Migration 003 is PostgreSQL-specific (RLS and role checks). SQLite is a
    # development/test backend and must never pretend to exercise those controls.
    if not DATABASE_URL:
        # Skip only PostgreSQL-only RLS migrations. Portable migrations added
        # later (for example account tokens) still run in SQLite tests.
        files = [path for path in files if int(path.name.split("_", 1)[0]) not in {3, 4, 6, 8}]
    applied_count = 0
    with db(migration=True) as con:
        con.execute(
            """CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                filename TEXT NOT NULL,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )"""
        )
        existing = {
            int(row["version"]): row
            for row in con.execute(
                "SELECT version,filename,checksum,applied_at FROM schema_migrations ORDER BY version"
            ).fetchall()
        }
        for path in files:
            version = int(path.name.split("_", 1)[0])
            content = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
            previous = existing.get(version)
            if previous:
                if previous["filename"] != path.name or previous["checksum"] != checksum:
                    raise RuntimeError(
                        f"Applied migration {version} differs from the checked-in migration. "
                        "Never edit an applied migration; add a new migration instead."
                    )
                continue
            con.executescript(content)
            con.execute(
                "INSERT INTO schema_migrations(version,filename,checksum,applied_at) VALUES(?,?,?,?)",
                (version, path.name, checksum, iso_now()),
            )
            applied_count += 1
        expected = {int(path.name.split("_", 1)[0]) for path in files}
        unexpected = set(existing) - expected
        if unexpected:
            raise RuntimeError(f"Database contains unknown migration versions: {sorted(unexpected)}")
    return applied_count


def assert_schema_current() -> None:
    files = _migration_files()
    if not DATABASE_URL:
        files = [path for path in files if int(path.name.split("_", 1)[0]) not in {3, 4, 6, 8}]
    with db() as con:
        try:
            rows = con.execute(
                "SELECT version,filename,checksum FROM schema_migrations ORDER BY version"
            ).fetchall()
        except Exception as exc:
            raise RuntimeError(
                "Database schema is not initialised. Run the explicit migration command "
                "with the migration database credentials before starting the web service."
            ) from exc
    applied = {int(row["version"]): row for row in rows}
    for path in files:
        version = int(path.name.split("_", 1)[0])
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        row = applied.get(version)
        if not row:
            raise RuntimeError(
                f"Database migration {path.name} is pending. Run the migration command before deployment."
            )
        if row["filename"] != path.name or row["checksum"] != checksum:
            raise RuntimeError(
                f"Database migration {version} checksum mismatch. Restore the original migration "
                "or add a new forward migration."
            )
    if set(applied) != {int(path.name.split("_", 1)[0]) for path in files}:
        raise RuntimeError("Database has migration versions not present in this release.")


def migrate_database() -> None:
    count = apply_migrations()
    print(f"Database migration check complete; {count} migration(s) applied.")


if __name__ == "__main__":
    migrate_database()
