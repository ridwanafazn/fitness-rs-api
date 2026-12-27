"""Permanently delete accounts whose deletion grace period has ended.

    DATABASE_URL=... python scripts/purge_accounts.py --dry-run
    DATABASE_URL=... python scripts/purge_accounts.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.db.session import dispose_database, init_database  # noqa: E402
from app.services.account_deletion import due_account_ids, purge_due_accounts  # noqa: E402
from app.services.identity import utcnow  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Delete accounts past their grace period.")
    parser.add_argument("--dry-run", action="store_true", help="Only count the due accounts.")
    args = parser.parse_args()

    engine, session_factory = init_database(get_settings())
    if engine is None or session_factory is None:
        print("DATABASE_URL is not set.", file=sys.stderr)
        return 2
    try:
        with session_factory() as session:
            due = len(due_account_ids(session, utcnow()))
        if args.dry_run:
            print(f"due={due} deleted=0 (dry run)")
            return 0
        deleted = purge_due_accounts(session_factory)
        print(f"due={due} deleted={deleted}")
        return 0 if deleted == due else 1
    finally:
        dispose_database(engine)


if __name__ == "__main__":
    raise SystemExit(main())
