"""Explicit database migration entry point.

Set DATABASE_URL to the target database and run:
    python -m raheb_human.api.migrate
"""
from .migrations import migrate_database

if __name__ == "__main__":
    migrate_database()
