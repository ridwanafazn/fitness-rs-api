"""Concurrent progress rebuilds on real Postgres (SQLite cannot show this race)."""

from __future__ import annotations

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import create_engine, func, select

from app.db.base import Base
from app.db.models import DailyMetric, User, WorkoutSession
from app.db.session import build_session_factory
from app.db.url import normalize_database_url
from app.services.progress import refresh_progress

# Never falls back to DATABASE_URL: this test creates and drops every table.
POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
WORKERS = 6


@pytest.mark.integration
@pytest.mark.skipif(not POSTGRES_URL, reason="TEST_POSTGRES_URL is not set")
def test_parallel_refresh_does_not_conflict():
    engine = create_engine(normalize_database_url(POSTGRES_URL), pool_size=WORKERS)
    assert engine.url.host in {"localhost", "127.0.0.1"}, "refusing a remote database"
    Base.metadata.create_all(engine)
    try:
        factory = build_session_factory(engine)
        now = datetime.now(UTC)
        today = now.date()
        user_id = uuid.uuid4()
        with factory() as session:
            session.add(User(id=user_id, auth_issuer="test", auth_subject=str(user_id)))
            session.flush()
            for days_ago in range(10):
                moment = now - timedelta(days=days_ago)
                session.add(
                    WorkoutSession(
                        owner_user_id=user_id,
                        title="Workout",
                        focus="upper",
                        status="completed",
                        timezone="UTC",
                        started_at=moment,
                        completed_at=moment,
                    )
                )
            session.commit()

        for _ in range(5):
            barrier = Barrier(WORKERS)

            def refresh(_worker: int, barrier: Barrier = barrier) -> None:
                with factory() as session:
                    barrier.wait(timeout=10)
                    refresh_progress(
                        session,
                        owner_user_id=user_id,
                        from_date=today - timedelta(days=29),
                        to_date=today,
                        timezone_name="UTC",
                    )

            with ThreadPoolExecutor(WORKERS) as pool:
                list(pool.map(refresh, range(WORKERS)))

        with factory() as session:
            assert session.scalar(select(func.count()).select_from(DailyMetric)) == 10
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
