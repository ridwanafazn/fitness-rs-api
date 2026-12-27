"""The real delete that follows the account deletion grace period."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text

from app.core.config import Settings
from app.db.base import Base
from app.db.models import (
    AuditLog,
    Consent,
    Feedback,
    Plan,
    Profile,
    TrainerInvitation,
    UnsafeReport,
    User,
    UserInjury,
    UserRole,
    WorkoutSession,
)
from app.db.session import build_session_factory, create_db_engine
from app.db.url import normalize_database_url
from app.main import create_app
from app.services import account_deletion
from app.services.account_deletion import purge_due_accounts
from app.services.identity import utcnow

ROOT = Path(__file__).resolve().parents[2]
POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
AUTH_SCHEMA = """
CREATE SCHEMA neon_auth;
CREATE TABLE neon_auth."user" (id uuid PRIMARY KEY, email text NOT NULL);
CREATE TABLE neon_auth.account (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), password text,
    "userId" uuid NOT NULL REFERENCES neon_auth."user" (id) ON DELETE CASCADE);
CREATE TABLE neon_auth.verification (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), identifier text, value text);
"""


@pytest.fixture(params=["sqlite", "postgres"])
def factory(request, tmp_path):
    if request.param == "sqlite":
        url = f"sqlite+pysqlite:///{(tmp_path / 'purge.db').as_posix()}"
        engine = create_db_engine(url, Settings(environment="test"))
    else:
        if not POSTGRES_URL:
            pytest.skip("TEST_POSTGRES_URL is not set")
        engine = create_engine(normalize_database_url(POSTGRES_URL))
        assert engine.url.host in {"localhost", "127.0.0.1"}, "refusing a remote database"
        with engine.begin() as connection:
            connection.execute(text(AUTH_SCHEMA))
    Base.metadata.create_all(engine)
    try:
        yield build_session_factory(engine)
    finally:
        Base.metadata.drop_all(engine)
        if request.param == "postgres":
            with engine.begin() as connection:
                connection.execute(text("DROP SCHEMA neon_auth CASCADE"))
        engine.dispose()


def add_user(factory, name: str, *, due_in_days: int | None) -> User:
    """A user with a row in every kind of table that holds personal data."""

    now = utcnow()
    user = User(
        auth_issuer="https://issuer.test",
        auth_subject=str(uuid.uuid4()),
        email=f"{name}@example.com",
        display_name=f"Name-{name}",
    )
    if due_in_days is not None:
        user.deletion_requested_at = now - timedelta(days=30)
        user.deletion_scheduled_for = now + timedelta(days=due_in_days)
    with factory() as session:
        session.add(user)
        session.flush()
        owned = {"owner_user_id": user.id}
        session.add_all(
            [
                Profile(user_id=user.id),
                UserInjury(user_id=user.id, term=f"knee-{name}", body_parts=["calves"]),
                Consent(user_id=user.id, kind="health_data_processing", version="1"),
                WorkoutSession(
                    **owned,
                    title="Workout",
                    focus="upper",
                    status="completed",
                    timezone="UTC",
                    started_at=now,
                    notes=f"note-{name}",
                ),
                Feedback(**owned, rating=1, comment=f"comment-{name}"),
                UnsafeReport(
                    reporter_user_id=user.id,
                    exercise_id="1",
                    reason=f"reason-{name}",
                    resolution_note=f"resolution-{name}",
                    severity="low",
                    status="open",
                ),
                TrainerInvitation(
                    trainer_user_id=user.id,
                    client_email=f"{name}@example.com",
                    token_hash=uuid.uuid4().hex,
                    expires_at=now,
                ),
                AuditLog(actor_user_id=user.id, action="a", resource_id=str(user.id)),
                AuditLog(action="b", metadata_json={"trainer_user_id": str(user.id)}),
            ]
        )
        if session.get_bind().dialect.name == "postgresql":
            params = {"id": user.auth_subject, "email": user.email}
            for statement in (
                'INSERT INTO neon_auth."user" (id, email) VALUES (:id, :email)',
                """INSERT INTO neon_auth.account ("userId", password) VALUES (:id, 'hash')""",
                "INSERT INTO neon_auth.verification (identifier, value) VALUES ('reset', :id)",
                "INSERT INTO neon_auth.verification (identifier, value) "
                "VALUES ('sign-in-otp-' || :email, '123456')",
            ):
                session.execute(text(statement), params)
        session.commit()
    return user


def dump(factory) -> str:
    """Every value in every table as one searchable string."""

    with factory() as session:
        rows = [
            [str(value) for value in row]
            for table in Base.metadata.sorted_tables
            for row in session.execute(select(table))
        ]
        if session.get_bind().dialect.name == "postgresql":
            for table in ('"user"', "account", "verification"):
                rows += [
                    [str(value) for value in row]
                    for row in session.execute(text(f"SELECT * FROM neon_auth.{table}"))
                ]
    return json.dumps(rows).lower()


def traces(user: User, name: str) -> list[str]:
    return [str(user.id), user.id.hex, user.auth_subject, name]


@pytest.mark.integration
def test_purge_leaves_no_trace_and_spares_everyone_else(factory):
    gone = add_user(factory, "zelda", due_in_days=-1)
    waiting = add_user(factory, "walter", due_in_days=1)
    active = add_user(factory, "alice", due_in_days=None)
    with factory() as session:  # accepted under an older address, sent by someone else
        session.add(
            TrainerInvitation(
                trainer_user_id=active.id,
                client_user_id=gone.id,
                client_email="old-zelda@example.com",
                token_hash="old",
                expires_at=utcnow(),
            )
        )
        session.commit()
    before = dump(factory)
    assert all(trace in before for trace in (str(gone.auth_subject), "reason-zelda"))

    assert purge_due_accounts(factory) == 1

    after = dump(factory)
    assert [trace for trace in traces(gone, "zelda") if trace in after] == []
    for user, name in ((waiting, "walter"), (active, "alice")):
        for marker in (user.auth_subject, f"{name}@", f"reason-{name}", f"note-{name}"):
            assert after.count(marker) == before.count(marker), marker
    with factory() as session:
        assert session.scalar(select(AuditLog).where(AuditLog.action == "account.deleted"))
        # The safety report itself stays, without the reporter or their words.
        assert len(session.scalars(select(UnsafeReport)).all()) == 3
        assert session.scalars(select(Plan)).all() == []

    assert purge_due_accounts(factory) == 0


@pytest.mark.integration
def test_a_failed_account_stays_intact_and_does_not_stop_the_rest(factory, monkeypatch):
    first = add_user(factory, "zelda", due_in_days=-2)
    add_user(factory, "yusuf", due_in_days=-1)
    real = account_deletion._delete_login

    def fail_for_first(session, auth_subject, email):
        if auth_subject == first.auth_subject:
            raise RuntimeError("auth tables unavailable")
        real(session, auth_subject, email)

    monkeypatch.setattr(account_deletion, "_delete_login", fail_for_first)
    assert purge_due_accounts(factory) == 1
    after = dump(factory)
    assert "reason-zelda" in after and "note-zelda" in after
    assert "yusuf" not in after

    monkeypatch.undo()
    assert purge_due_accounts(factory) == 1


@pytest.mark.integration
@pytest.mark.parametrize("enabled", [True, False])
def test_the_app_purges_at_startup_only_when_enabled(tmp_path, dataset_path, enabled):
    settings = Settings(
        environment="test",
        dataset_path=dataset_path,
        rate_limit_enabled=False,
        metrics_enabled=False,
        database_url=f"sqlite+pysqlite:///{(tmp_path / 'app.db').as_posix()}",
        db_auto_create=True,
        account_purge_enabled=enabled,
    )
    with TestClient(create_app(settings)) as client:
        factory = client.app.state.session_factory
        add_user(factory, "zelda", due_in_days=-1)
    with TestClient(create_app(settings)) as client:
        factory = client.app.state.session_factory
        deadline = time.monotonic() + (5 if enabled else 0.5)
        while "zelda" in dump(factory) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ("zelda" in dump(factory)) is not enabled


@pytest.mark.integration
def test_maintenance_scripts(tmp_path):
    settings = Settings(environment="test")
    url = f"sqlite+pysqlite:///{(tmp_path / 'scripts.db').as_posix()}"
    engine = create_db_engine(url, settings)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    add_user(factory, "zelda", due_in_days=-1)
    admin = add_user(factory, "alice", due_in_days=None)

    def run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / script), *args],
            env={**os.environ, "DATABASE_URL": url, "ENVIRONMENT": "test"},
            capture_output=True,
            text=True,
            timeout=60,
        )

    assert "due=1 deleted=0" in run("purge_accounts.py", "--dry-run").stdout
    assert "zelda" in dump(factory)
    assert "due=1 deleted=1" in run("purge_accounts.py").stdout
    assert "zelda" not in dump(factory)

    for _ in range(2):  # granting twice is harmless
        assert run("grant_admin.py", str(admin.id)).returncode == 0
    with factory() as session:
        assert session.scalars(select(UserRole.role)).all() == ["platform_admin"]
    assert run("grant_admin.py", str(uuid.uuid4())).returncode == 1
    engine.dispose()
