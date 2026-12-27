"""Permanent deletion of accounts whose grace period has ended.

``DELETE /me`` only blocks the account and sets ``deletion_scheduled_for``.
This module does the real delete, one transaction per account, so a failure
leaves that account fully intact and it is retried on the next run.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from threading import Event
from typing import List, Optional

from sqlalchemy import String, cast, delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.db.models import (
    AuditLog,
    OrganizationInvitation,
    TrainerInvitation,
    UnsafeReport,
    User,
)
from app.db.session import SessionFactory
from app.services.audit import record_audit
from app.services.identity import utcnow

logger = logging.getLogger("fitness_api")

PURGE_INTERVAL_SECONDS = 24 * 60 * 60
REDACTED = "[dihapus]"


def due_account_ids(session: Session, now: datetime) -> List[uuid.UUID]:
    return list(
        session.scalars(
            select(User.id)
            .where(User.deletion_requested_at.is_not(None), User.deletion_scheduled_for <= now)
            .order_by(User.deletion_scheduled_for)
        ).all()
    )


def _delete_login(session: Session, auth_subject: str, email: Optional[str]) -> None:
    """Delete the Neon Auth identity, which lives in the same database.

    Without this the email and password hash would survive, and signing in
    again would quietly recreate the account.
    """

    if session.get_bind().dialect.name != "postgresql":
        return
    if session.scalar(text("SELECT to_regclass('neon_auth.\"user\"')")) is None:
        return
    params = {"subject": auth_subject}
    session.execute(text("DELETE FROM neon_auth.verification WHERE value = :subject"), params)
    if email:
        # One-time codes keep the address in the identifier.
        prefixes = ("", "sign-in-otp-", "email-verification-otp-", "forget-password-otp-")
        session.execute(
            text("DELETE FROM neon_auth.verification WHERE lower(identifier) = ANY(:identifiers)"),
            {"identifiers": [prefix + email for prefix in prefixes]},
        )
    # Sessions and credentials cascade from the user row.
    session.execute(text('DELETE FROM neon_auth."user" WHERE id::text = :subject'), params)


def _purge_account(session: Session, user_id: uuid.UUID, now: datetime) -> bool:
    user = session.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.deletion_requested_at.is_not(None),
            User.deletion_scheduled_for <= now,
        )
        .with_for_update(skip_locked=True)
    )
    if user is None:
        return False

    # These rows outlive the user (ON DELETE SET NULL), so clear what is personal.
    session.execute(
        update(UnsafeReport)
        .where(UnsafeReport.reporter_user_id == user_id)
        .values(reason=REDACTED, resolution_note=None)
    )
    session.execute(
        update(AuditLog)
        .where(
            or_(
                AuditLog.resource_id == str(user_id),
                cast(AuditLog.metadata_json, String).contains(str(user_id)),
            )
        )
        .values(resource_id=None, metadata_json={})
    )
    email = user.email.lower() if user.email else None
    # An accepted invitation can still hold an older address of this user.
    session.execute(
        delete(TrainerInvitation).where(
            or_(
                TrainerInvitation.client_user_id == user_id,
                func.lower(TrainerInvitation.client_email) == email,
            )
        )
    )
    if email:
        session.execute(
            delete(OrganizationInvitation).where(
                func.lower(OrganizationInvitation.email) == email
            )
        )
    _delete_login(session, user.auth_subject, email)
    session.execute(delete(User).where(User.id == user_id))
    record_audit(
        session,
        actor_user_id=None,
        actor_role="system",
        action="account.deleted",
        resource_type="user",
    )
    session.commit()
    return True


def purge_due_accounts(session_factory: SessionFactory) -> int:
    """Delete every due account and return how many were deleted."""

    now = utcnow()
    with session_factory() as session:
        due = due_account_ids(session, now)

    deleted = 0
    for user_id in due:
        try:
            with session_factory() as session:
                deleted += _purge_account(session, user_id, now)
        except Exception:
            logger.exception("account_purge_failed")
    if due:
        logger.info("account_purge", extra={"due": len(due), "deleted": deleted})
    return deleted


def run_purge_loop(session_factory: SessionFactory, stop: Event) -> None:
    """Purge at startup and then daily until ``stop`` is set."""

    while not stop.is_set():
        try:
            purge_due_accounts(session_factory)
        except Exception:
            logger.exception("account_purge_failed")
        stop.wait(PURGE_INTERVAL_SECONDS)
