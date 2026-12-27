"""Give one existing user the platform_admin role.

The user ID is shown in the app under Akun > Advanced.

    DATABASE_URL=... python scripts/grant_admin.py <user-id>
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.db.models import User, UserRole  # noqa: E402
from app.db.session import dispose_database, init_database  # noqa: E402
from app.services.audit import record_audit  # noqa: E402

ROLE = "platform_admin"


def main() -> int:
    parser = argparse.ArgumentParser(description="Grant the platform_admin role.")
    parser.add_argument("user_id", type=uuid.UUID)
    user_id = parser.parse_args().user_id

    engine, session_factory = init_database(get_settings())
    if engine is None or session_factory is None:
        print("DATABASE_URL is not set.", file=sys.stderr)
        return 2
    try:
        with session_factory() as session:
            if session.get(User, user_id) is None:
                print("User not found.", file=sys.stderr)
                return 1
            existing = session.scalar(
                select(UserRole.id).where(
                    UserRole.user_id == user_id,
                    UserRole.role == ROLE,
                    UserRole.org_id.is_(None),
                )
            )
            if existing is None:
                session.add(UserRole(user_id=user_id, role=ROLE))
                record_audit(
                    session,
                    actor_user_id=None,
                    actor_role="system",
                    action="role.granted",
                    resource_type="user",
                    resource_id=str(user_id),
                    metadata={"role": ROLE},
                )
                session.commit()
            print(f"{ROLE} granted to {user_id}")
        return 0
    finally:
        dispose_database(engine)


if __name__ == "__main__":
    raise SystemExit(main())
