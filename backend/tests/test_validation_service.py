
import logging

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models.source_system import SourceSystem
from app.models.raw_transaction import RawTransaction
from app.models.transaction_validation_run import (
    TransactionValidationRun,
)
from app.models.transaction_validation_result import (
    TransactionValidationResult,
)

from app.modules.ingestion.schemas import PaymentIngestionRequest
from app.modules.ingestion.service import PaymentIngestionService

from app.modules.validation.repository import ValidationRepository
from app.modules.validation.service import (
    TransactionValidationService,
    ValidationBatchNotFoundError,
    ValidationBatchNotReadyError,
)


# --------------------------------------------------
# TEST DATA HELPERS
# --------------------------------------------------

def create_source_system(db):
    source = SourceSystem(
        code=f"VALIDATION_{uuid4().hex[:8]}",
        name="Validation Test Gateway",
        description="Transaction validation service test",
        is_active=True,
    )

    db.add(source)
    db.commit()
    db.refresh(source)

    return source


def create_transaction(
    transaction_id=None,
    amount="1500.00",
    currency="INR",
    transaction_type="PAYMENT",
):
    return {
        "external_transaction_id": (
            transaction_id or f"TXN-{uuid4().hex[:12]}"
        ),
        "amount": Decimal(amount),
        "currency": currency,
        "transaction_type": transaction_type,
        "transaction_timestamp": datetime(
            2026, 12, 26, 10, 30,
            tzinfo=timezone.utc,
        ),
        "raw_payload": {
            "payment_method": "UPI",
            "gateway_status": "SUCCESS",
        },
    }


def ingest_transactions(db, source, transactions):
    request = PaymentIngestionRequest(
        source_system_id=source.id,
        idempotency_key=f"BATCH-{uuid4().hex[:12]}",
        transactions=transactions,
    )

    return PaymentIngestionService(db).ingest(request)


def get_batch_transactions(db, batch_id):
    statement = select(RawTransaction).where(
        RawTransaction.batch_id == batch_id
    )

    return list(db.scalars(statement).all())


def get_batch_validation_runs(db, batch_id):
    statement = select(TransactionValidationRun).where(
        TransactionValidationRun.batch_id == batch_id
    )

    return list(db.scalars(statement).all())


def get_run_results(db, run_id):
    statement = select(TransactionValidationResult).where(
        TransactionValidationResult.run_id == run_id
    )

    return list(db.scalars(statement).all())


# --------------------------------------------------
# SUCCESSFUL VALIDATION
# --------------------------------------------------

def test_validate_all_valid_transactions(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [
            create_transaction(amount="1500.00"),
            create_transaction(amount="2500.00"),
        ],
    )

    batch_id = ingestion.batch.id

    assert all(
        transaction.validation_status == "PENDING"
        for transaction in ingestion.transactions
    )

    run = TransactionValidationService(db).run_batch(
        batch_id
    )

    db.expire_all()

    transactions = get_batch_transactions(db, batch_id)

    assert run.status == "COMPLETED"
    assert run.total_transactions == 2
    assert run.valid_transactions == 2
    assert run.invalid_transactions == 0

    assert len(transactions) == 2

    assert all(
        transaction.validation_status == "VALIDATED"
        for transaction in transactions
    )


def test_validate_all_invalid_transactions(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [
            create_transaction(amount="0"),
            create_transaction(amount="-500.00"),
        ],
    )

    batch_id = ingestion.batch.id

    run = TransactionValidationService(db).run_batch(
        batch_id
    )

    db.expire_all()

    transactions = get_batch_transactions(db, batch_id)

    assert run.status == "COMPLETED"
    assert run.total_transactions == 2
    assert run.valid_transactions == 0
    assert run.invalid_transactions == 2

    assert len(transactions) == 2

    assert all(
        transaction.validation_status == "INVALID"
        for transaction in transactions
    )


def test_validate_mixed_batch(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [
            create_transaction(
                transaction_id="VALID-TXN",
                amount="1500.00",
            ),
            create_transaction(
                transaction_id="INVALID-AMOUNT",
                amount="-100.00",
            ),
            create_transaction(
                transaction_id="INVALID-CURRENCY",
                currency="XYZ",
            ),
        ],
    )

    batch_id = ingestion.batch.id

    run = TransactionValidationService(db).run_batch(
        batch_id
    )

    db.expire_all()

    transactions = get_batch_transactions(db, batch_id)

    statuses = {
        transaction.external_transaction_id:
        transaction.validation_status
        for transaction in transactions
    }

    assert run.status == "COMPLETED"
    assert run.total_transactions == 3
    assert run.valid_transactions == 1
    assert run.invalid_transactions == 2

    assert statuses == {
        "VALID-TXN": "VALIDATED",
        "INVALID-AMOUNT": "INVALID",
        "INVALID-CURRENCY": "INVALID",
    }


# --------------------------------------------------
# VALIDATION RESULT PERSISTENCE
# --------------------------------------------------

def test_validation_rule_results_are_persisted(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [
            create_transaction(
                amount="-100.00",
                currency="XYZ",
            ),
        ],
    )

    transaction_id = ingestion.transactions[0].id

    run = TransactionValidationService(db).run_batch(
        ingestion.batch.id
    )

    db.expire_all()

    results = get_run_results(db, run.id)

    assert len(results) == 6

    assert all(
        result.transaction_id == transaction_id
        for result in results
    )

    expected_results = {
        "TXN_AMOUNT_POSITIVE": "FAILED",
        "TXN_CURRENCY_SUPPORTED": "FAILED",
        "TXN_TYPE_SUPPORTED": "PASSED",
        "TXN_EXTERNAL_ID_VALID": "PASSED",
        "TXN_TIMESTAMP_VALID": "PASSED",
        "TXN_SOURCE_ACTIVE": "PASSED",
    }

    actual_results = {
        result.rule_code: result.status
        for result in results
    }

    assert actual_results == expected_results

    assert all(result.message for result in results)


# --------------------------------------------------
# BATCH VALIDATION ERRORS
# --------------------------------------------------

def test_validation_batch_not_found(db):
    batch_id = uuid4()

    service = TransactionValidationService(db)

    with pytest.raises(ValidationBatchNotFoundError):
        service.run_batch(batch_id)

    assert get_batch_validation_runs(db, batch_id) == []


def test_incomplete_batch_cannot_be_validated(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    batch = ingestion.batch
    batch_id = batch.id

    batch.status = "PROCESSING"
    db.commit()

    service = TransactionValidationService(db)

    with pytest.raises(ValidationBatchNotReadyError):
        service.run_batch(batch_id)

    assert get_batch_validation_runs(db, batch_id) == []

    transactions = get_batch_transactions(db, batch_id)

    assert len(transactions) == 1
    assert transactions[0].validation_status == "PENDING"


# --------------------------------------------------
# SOURCE SYSTEM VALIDATION
# --------------------------------------------------

def test_inactive_source_system_validation(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    batch_id = ingestion.batch.id

    source.is_active = False
    db.commit()

    run = TransactionValidationService(db).run_batch(
        batch_id
    )

    db.expire_all()

    transactions = get_batch_transactions(db, batch_id)
    results = get_run_results(db, run.id)

    assert run.status == "COMPLETED"
    assert run.total_transactions == 1
    assert run.valid_transactions == 0
    assert run.invalid_transactions == 1

    assert transactions[0].validation_status == "INVALID"

    failed_rules = {
        result.rule_code
        for result in results
        if result.status == "FAILED"
    }

    assert failed_rules == {"TXN_SOURCE_ACTIVE"}


# --------------------------------------------------
# REVALIDATION AND VALIDATION HISTORY
# --------------------------------------------------

def test_revalidation_creates_new_run(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    batch_id = ingestion.batch.id

    service = TransactionValidationService(db)

    first_run = service.run_batch(batch_id)
    second_run = service.run_batch(batch_id)

    assert first_run.id != second_run.id

    assert first_run.status == "COMPLETED"
    assert second_run.status == "COMPLETED"

    runs = get_batch_validation_runs(db, batch_id)

    assert len(runs) == 2

    assert len(get_run_results(db, first_run.id)) == 6
    assert len(get_run_results(db, second_run.id)) == 6

    repository = ValidationRepository(db)

    latest_run = repository.get_latest_validation_run_by_batch(
        batch_id
    )

    assert latest_run.id == second_run.id


def test_revalidation_preserves_validation_history(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    batch_id = ingestion.batch.id
    transaction_id = ingestion.transactions[0].id

    service = TransactionValidationService(db)

    first_run = service.run_batch(batch_id)

    source.is_active = False
    db.commit()

    second_run = service.run_batch(batch_id)

    db.expire_all()

    first_results = get_run_results(db, first_run.id)
    second_results = get_run_results(db, second_run.id)

    assert len(first_results) == 6
    assert len(second_results) == 6

    assert all(
        result.status == "PASSED"
        for result in first_results
    )

    assert {
        result.rule_code
        for result in second_results
        if result.status == "FAILED"
    } == {"TXN_SOURCE_ACTIVE"}

    assert first_run.valid_transactions == 1
    assert first_run.invalid_transactions == 0

    assert second_run.valid_transactions == 0
    assert second_run.invalid_transactions == 1

    transaction = db.get(RawTransaction, transaction_id)

    assert transaction.validation_status == "INVALID"

    repository = ValidationRepository(db)

    latest_run = repository.get_latest_validation_run_by_batch(
        batch_id
    )

    assert latest_run.id == second_run.id

    history = repository.get_validation_results_by_transaction(
        transaction_id
    )

    assert len(history) == 12

    assert all(
        result.run_id == second_run.id
        for result in history[:6]
    )

    assert all(
        result.run_id == first_run.id
        for result in history[6:]
    )


# --------------------------------------------------
# EMPTY COMPLETED BATCH
# --------------------------------------------------

def test_validate_empty_completed_batch(db):
    source = create_source_system(db)

    transaction = create_transaction(
        transaction_id="DUPLICATE-TXN"
    )

    ingest_transactions(
        db,
        source,
        [transaction],
    )

    duplicate_ingestion = ingest_transactions(
        db,
        source,
        [transaction],
    )

    assert duplicate_ingestion.batch.accepted_records == 0
    assert duplicate_ingestion.batch.duplicate_records == 1

    run = TransactionValidationService(db).run_batch(
        duplicate_ingestion.batch.id
    )

    assert run.status == "COMPLETED"
    assert run.total_transactions == 0
    assert run.valid_transactions == 0
    assert run.invalid_transactions == 0

    assert get_run_results(db, run.id) == []


# --------------------------------------------------
# FAILURE AND ROLLBACK
# --------------------------------------------------

def test_validation_failure_rolls_back_partial_changes(
    db,
    monkeypatch,
):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [
            create_transaction(),
            create_transaction(),
        ],
    )

    batch_id = ingestion.batch.id

    service = TransactionValidationService(db)

    original_create_results = (
        service.repository.create_validation_results
    )

    call_count = 0

    def fail_during_result_persistence(*args, **kwargs):
        nonlocal call_count

        call_count += 1

        if call_count == 2:
            raise RuntimeError(
                "Simulated validation persistence failure"
            )

        results = original_create_results(*args, **kwargs)

        # Force actual database writes before the failure.
        db.flush()

        return results

    monkeypatch.setattr(
        service.repository,
        "create_validation_results",
        fail_during_result_persistence,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated validation persistence failure",
    ):
        service.run_batch(batch_id)

    assert call_count == 2

    db.expire_all()

    transactions = get_batch_transactions(db, batch_id)

    assert len(transactions) == 2

    assert all(
        transaction.validation_status == "PENDING"
        for transaction in transactions
    )

    runs = get_batch_validation_runs(db, batch_id)

    assert len(runs) == 1
    assert runs[0].status == "FAILED"

    results = db.scalars(
        select(TransactionValidationResult)
    ).all()

    assert len(results) == 0


def test_failed_validation_run_is_persisted(
    db,
    monkeypatch,
):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    batch_id = ingestion.batch.id

    def failing_validator(context):
        raise RuntimeError("Simulated validation failure")

    monkeypatch.setattr(
        "app.modules.validation.service.validate_transaction",
        failing_validator,
    )

    service = TransactionValidationService(db)

    with pytest.raises(
        RuntimeError,
        match="Simulated validation failure",
    ):
        service.run_batch(batch_id)

    db.expire_all()

    runs = get_batch_validation_runs(db, batch_id)

    assert len(runs) == 1

    failed_run = runs[0]

    assert failed_run.status == "FAILED"
    assert failed_run.total_transactions == 0
    assert failed_run.valid_transactions == 0
    assert failed_run.invalid_transactions == 0

    assert failed_run.started_at is not None
    assert failed_run.completed_at is not None

    assert get_run_results(db, failed_run.id) == []


# --------------------------------------------------
# VALIDATION AUDIT TIMESTAMPS
# --------------------------------------------------

def test_validation_run_timestamps(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    before_validation = datetime.now(timezone.utc)

    run = TransactionValidationService(db).run_batch(
        ingestion.batch.id
    )

    after_validation = datetime.now(timezone.utc)

    db.refresh(run)

    assert run.started_at is not None
    assert run.created_at is not None
    assert run.completed_at is not None

    assert run.started_at.tzinfo is not None
    assert run.completed_at.tzinfo is not None

    assert (
        before_validation
        <= run.started_at
        <= run.completed_at
        <= after_validation
    )

    assert run.created_at == run.started_at


# --------------------------------------------------
# RAW TRANSACTION DATA INTEGRITY
# --------------------------------------------------

def test_validation_preserves_raw_transaction_data(db):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction(amount="-500.00")],
    )

    transaction = ingestion.transactions[0]
    transaction_id = transaction.id

    original_data = {
        "id": transaction.id,
        "batch_id": transaction.batch_id,
        "source_system_id": transaction.source_system_id,
        "external_transaction_id": (
            transaction.external_transaction_id
        ),
        "amount": transaction.amount,
        "currency": transaction.currency,
        "transaction_type": transaction.transaction_type,
        "transaction_timestamp": (
            transaction.transaction_timestamp
        ),
        "raw_payload": deepcopy(transaction.raw_payload),
        "received_at": transaction.received_at,
    }

    assert transaction.validation_status == "PENDING"

    TransactionValidationService(db).run_batch(
        ingestion.batch.id
    )

    db.expire_all()

    updated_transaction = db.get(
        RawTransaction,
        transaction_id,
    )

    assert updated_transaction.validation_status == "INVALID"

    for field, original_value in original_data.items():
        assert (
            getattr(updated_transaction, field)
            == original_value
        )


# --------------------------------------------------
# VALIDATION FAILURE RECOVERY
# --------------------------------------------------

def test_failed_revalidation_preserves_previous_success(
    db,
    monkeypatch,
):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [
            create_transaction(),
            create_transaction(),
        ],
    )

    batch_id = ingestion.batch.id

    service = TransactionValidationService(db)

    # First validation succeeds.
    first_run = service.run_batch(batch_id)
    first_run_id = first_run.id

    assert first_run.status == "COMPLETED"
    assert first_run.valid_transactions == 2
    assert first_run.invalid_transactions == 0

    original_results = {
        result.id: (
            result.transaction_id,
            result.rule_code,
            result.status,
            result.message,
            result.created_at,
        )
        for result in get_run_results(db, first_run_id)
    }

    assert len(original_results) == 12

    # Change the source system so that a successful
    # revalidation would mark both transactions INVALID.
    source.is_active = False
    db.commit()

    original_create_results = (
        service.repository.create_validation_results
    )

    call_count = 0

    def fail_during_revalidation(*args, **kwargs):
        nonlocal call_count

        call_count += 1

        if call_count == 2:
            raise RuntimeError(
                "Simulated revalidation failure"
            )

        results = original_create_results(
            *args,
            **kwargs,
        )

        # Force partial changes into PostgreSQL
        # before the second transaction fails.
        db.flush()

        return results

    monkeypatch.setattr(
        service.repository,
        "create_validation_results",
        fail_during_revalidation,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated revalidation failure",
    ):
        service.run_batch(batch_id)

    assert call_count == 2

    db.expire_all()

    # Previously validated transactions must retain
    # their last successfully committed status.
    transactions = get_batch_transactions(
        db,
        batch_id,
    )

    assert len(transactions) == 2

    assert all(
        transaction.validation_status == "VALIDATED"
        for transaction in transactions
    )

    runs = get_batch_validation_runs(
        db,
        batch_id,
    )

    assert len(runs) == 2

    completed_runs = [
        run for run in runs
        if run.status == "COMPLETED"
    ]

    failed_runs = [
        run for run in runs
        if run.status == "FAILED"
    ]

    assert len(completed_runs) == 1
    assert len(failed_runs) == 1

    completed_run = completed_runs[0]
    failed_run = failed_runs[0]

    assert completed_run.id == first_run_id

    assert completed_run.total_transactions == 2
    assert completed_run.valid_transactions == 2
    assert completed_run.invalid_transactions == 0

    assert failed_run.total_transactions == 0
    assert failed_run.valid_transactions == 0
    assert failed_run.invalid_transactions == 0

    assert get_run_results(db, failed_run.id) == []

    # Verify that all historical rule results remain
    # unchanged after the failed revalidation.
    persisted_results = {
        result.id: (
            result.transaction_id,
            result.rule_code,
            result.status,
            result.message,
            result.created_at,
        )
        for result in get_run_results(db, first_run_id)
    }

    assert persisted_results == original_results

    repository = ValidationRepository(db)

    latest_run = (
        repository.get_latest_validation_run_by_batch(
            batch_id
        )
    )

    assert latest_run.id == failed_run.id

    for transaction in transactions:
        history = (
            repository.get_validation_results_by_transaction(
                transaction.id
            )
        )

        assert len(history) == 6

        assert all(
            result.run_id == first_run_id
            for result in history
        )

        assert all(
            result.status == "PASSED"
            for result in history
        )


def test_successful_retry_after_failed_validation(
    db,
    monkeypatch,
):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    batch_id = ingestion.batch.id
    transaction_id = ingestion.transactions[0].id

    service = TransactionValidationService(db)

    def failing_validator(context):
        raise RuntimeError(
            "Temporary validation failure"
        )

    # Simulate a temporary technical failure.
    with monkeypatch.context() as patch:
        patch.setattr(
            "app.modules.validation.service.validate_transaction",
            failing_validator,
        )

        with pytest.raises(
            RuntimeError,
            match="Temporary validation failure",
        ):
            service.run_batch(batch_id)

    # The original validator is automatically restored
    # when the monkeypatch context exits.
    db.expire_all()

    runs = get_batch_validation_runs(
        db,
        batch_id,
    )

    assert len(runs) == 1

    failed_run = runs[0]
    failed_run_id = failed_run.id

    assert failed_run.status == "FAILED"

    assert get_run_results(
        db,
        failed_run_id,
    ) == []

    transaction = db.get(
        RawTransaction,
        transaction_id,
    )

    assert transaction.validation_status == "PENDING"

    # Retry after the temporary issue has been resolved.
    successful_run = service.run_batch(batch_id)
    successful_run_id = successful_run.id

    db.expire_all()

    assert successful_run_id != failed_run_id

    assert successful_run.status == "COMPLETED"
    assert successful_run.total_transactions == 1
    assert successful_run.valid_transactions == 1
    assert successful_run.invalid_transactions == 0

    transaction = db.get(
        RawTransaction,
        transaction_id,
    )

    assert transaction.validation_status == "VALIDATED"

    runs = get_batch_validation_runs(
        db,
        batch_id,
    )

    assert len(runs) == 2

    run_statuses = {
        run.id: run.status
        for run in runs
    }

    assert run_statuses == {
        failed_run_id: "FAILED",
        successful_run_id: "COMPLETED",
    }

    assert get_run_results(
        db,
        failed_run_id,
    ) == []

    successful_results = get_run_results(
        db,
        successful_run_id,
    )

    assert len(successful_results) == 6

    assert all(
        result.status == "PASSED"
        for result in successful_results
    )

    repository = ValidationRepository(db)

    latest_run = (
        repository.get_latest_validation_run_by_batch(
            batch_id
        )
    )

    assert latest_run.id == successful_run_id

    history = (
        repository.get_validation_results_by_transaction(
            transaction_id
        )
    )

    assert len(history) == 6

    assert all(
        result.run_id == successful_run_id
        for result in history
    )


# --------------------------------------------------
# FAILURE RECORDING AND ERROR LOGGING
# --------------------------------------------------

def test_failure_recording_error_preserves_original_exception(
    db,
    monkeypatch,
    caplog,
):
    source = create_source_system(db)

    ingestion = ingest_transactions(
        db,
        source,
        [create_transaction()],
    )

    batch_id = ingestion.batch.id
    transaction_id = ingestion.transactions[0].id

    service = TransactionValidationService(db)

    def failing_validator(context):
        raise RuntimeError(
            "Original validation failure"
        )

    def failing_failure_recorder(validation_run):
        raise RuntimeError(
            "Unable to persist failed validation run"
        )

    monkeypatch.setattr(
        "app.modules.validation.service.validate_transaction",
        failing_validator,
    )

    monkeypatch.setattr(
        service.repository,
        "fail_validation_run",
        failing_failure_recorder,
    )

    with caplog.at_level(
        logging.ERROR,
        logger="app.modules.validation.service",
    ):
        with pytest.raises(
            RuntimeError,
            match="^Original validation failure$",
        ):
            service.run_batch(batch_id)

    db.expire_all()

    # Verify that both unsuccessful runs were rolled back.
    assert get_batch_validation_runs(
        db,
        batch_id,
    ) == []

    transaction = db.get(
        RawTransaction,
        transaction_id,
    )

    assert transaction is not None
    assert transaction.validation_status == "PENDING"

    repository = ValidationRepository(db)

    assert (
        repository.get_validation_results_by_transaction(
            transaction_id
        )
        == []
    )

    # Verify that both failures were logged.
    error_records = [
        record
        for record in caplog.records
        if record.name == "app.modules.validation.service"
        and record.levelno == logging.ERROR
    ]

    assert len(error_records) == 2

    # Verify the original validation failure log.
    original_record = error_records[0]

    assert (
        "Transaction validation failed"
        in original_record.getMessage()
    )

    assert str(batch_id) in original_record.getMessage()
    assert original_record.exc_info is not None

    assert str(original_record.exc_info[1]) == (
        "Original validation failure"
    )

    # Verify the secondary failure recording log.
    secondary_record = error_records[1]

    assert (
        "Failed to persist validation failure"
        in secondary_record.getMessage()
    )

    assert str(batch_id) in secondary_record.getMessage()
    assert secondary_record.exc_info is not None

    assert str(secondary_record.exc_info[1]) == (
        "Unable to persist failed validation run"
    )
