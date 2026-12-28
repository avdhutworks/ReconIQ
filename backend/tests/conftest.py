
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.main import app as fastapi_app
from app.models.source_system import SourceSystem
from app.models.ingestion_batch import IngestionBatch
from app.models.raw_transaction import RawTransaction
from app.models.transaction_validation_run import (
    TransactionValidationRun,
)
from app.models.transaction_validation_result import (
    TransactionValidationResult,
)

# Register all SQLAlchemy models.
import app.models  # noqa: F401


BACKEND_DIR = Path(__file__).resolve().parents[1]

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://reconiq:local_dev_password"
    "@localhost:5432/reconiq_test",
)

# Safety check: never allow automated tests to use the development DB.
database_name = make_url(TEST_DATABASE_URL).database

if database_name != "reconiq_test":
    raise RuntimeError(
        "Tests must use the dedicated 'reconiq_test' database. "
        f"Current database: {database_name}"
    )


def pytest_sessionstart(session):
    """
    Fail immediately when the test database is unavailable.
    """
    engine = create_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=True,
    )

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    except OperationalError:
        pytest.exit(
            "Test database unavailable.\n"
            "Please start Docker using: docker compose up -d",
            returncode=4,
        )

    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def test_engine():
    """
    Initialize the dedicated test database using Alembic migrations.
    """
    engine = create_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=True,
    )

    try:
        with engine.begin() as connection:
            actual_database = connection.scalar(
                text("SELECT current_database()")
            )

            if actual_database != "reconiq_test":
                raise RuntimeError(
                    "Unsafe test database connection. "
                    f"Connected to: {actual_database}"
                )

            alembic_config = Config(
                str(BACKEND_DIR / "alembic.ini")
            )

            alembic_config.set_main_option(
                "script_location",
                str(BACKEND_DIR / "migrations"),
            )

            # Explicitly supply the verified test database connection.
            alembic_config.attributes["connection"] = connection

            command.upgrade(alembic_config, "head")

        yield engine

    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def concurrency_session_factory(test_engine):
    """
    Create independent sessions for concurrency tests.
    """
    return sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


@pytest.fixture
def concurrency_source_system_id(concurrency_session_factory):
    """
    Create a committed source system visible to independent
    database sessions used by concurrency tests.
    """
    with concurrency_session_factory() as db:
        source_system = SourceSystem(
            code=f"CONCURRENCY_{uuid4().hex[:12]}",
            name="Concurrency Test Source",
            description="Source system for concurrency tests",
            is_active=True,
        )

        db.add(source_system)
        db.commit()
        db.refresh(source_system)

        source_system_id = source_system.id

    try:
        yield str(source_system_id)

    finally:
        with concurrency_session_factory() as db:
            transaction_ids = select(RawTransaction.id).where(
                RawTransaction.source_system_id == source_system_id
            )

            batch_ids = select(IngestionBatch.id).where(
                IngestionBatch.source_system_id == source_system_id
            )

            validation_run_ids = select(
                TransactionValidationRun.id
            ).where(
                TransactionValidationRun.batch_id.in_(batch_ids)
            )

            # Delete validation results before their parent records.
            db.execute(
                delete(TransactionValidationResult).where(
                    TransactionValidationResult.transaction_id.in_(
                        transaction_ids
                    )
                    | TransactionValidationResult.run_id.in_(
                        validation_run_ids
                    )
                )
            )

            db.execute(
                delete(TransactionValidationRun).where(
                    TransactionValidationRun.batch_id.in_(batch_ids)
                )
            )

            db.execute(
                delete(RawTransaction).where(
                    RawTransaction.source_system_id == source_system_id
                )
            )

            db.execute(
                delete(IngestionBatch).where(
                    IngestionBatch.source_system_id == source_system_id
                )
            )

            db.execute(
                delete(SourceSystem).where(
                    SourceSystem.id == source_system_id
                )
            )

            db.commit()


@pytest.fixture
def source_system_id(client):
    response = client.post(
        "/api/v1/source-systems",
        json={
            "code": f"TEST_{uuid4().hex[:8]}",
            "name": "Test Payment Gateway",
            "description": "Automated test source system",
        },
    )

    assert response.status_code == 201

    return response.json()["id"]


@pytest.fixture
def db(test_engine):
    """
    Give each test an isolated transaction.

    Service methods may call commit(). SQLAlchemy's
    create_savepoint mode keeps those commits inside
    the outer test transaction.
    """
    with test_engine.connect() as connection:
        outer_transaction = connection.begin()

        try:
            # Delete dependent records before parent records.
            for table in reversed(Base.metadata.sorted_tables):
                connection.execute(table.delete())

            with Session(
                bind=connection,
                autoflush=False,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session

        finally:
            if outer_transaction.is_active:
                outer_transaction.rollback()


@pytest.fixture
def client(db):
    """
    FastAPI TestClient using the isolated test session.
    """
    def override_get_db():
        yield db

    fastapi_app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(fastapi_app) as test_client:
            yield test_client

    finally:
        fastapi_app.dependency_overrides.pop(get_db, None)
