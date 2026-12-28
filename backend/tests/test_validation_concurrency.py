
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Barrier
from time import monotonic, sleep
from uuid import uuid4

from sqlalchemy import select, text

from app.models.raw_transaction import RawTransaction
from app.models.transaction_validation_run import (
    TransactionValidationRun,
)

from app.modules.ingestion.schemas import PaymentIngestionRequest
from app.modules.ingestion.service import PaymentIngestionService

from app.modules.validation.repository import ValidationRepository
from app.modules.validation.service import TransactionValidationService

from tests.helpers.payload_helpers import build_payload
from tests.helpers.concurrency_helpers import execute_concurrently


EXPECTED_RULE_CODES = {
    "TXN_AMOUNT_POSITIVE",
    "TXN_CURRENCY_SUPPORTED",
    "TXN_TYPE_SUPPORTED",
    "TXN_EXTERNAL_ID_VALID",
    "TXN_TIMESTAMP_VALID",
    "TXN_SOURCE_ACTIVE",
}


# --------------------------------------------------
# TEST DATA HELPERS
# --------------------------------------------------

def create_committed_batch(
    session_factory,
    source_system_id,
    transaction_count=2,
):
    payload = build_payload(
        source_system_id,
        f"VALIDATION-BATCH-{uuid4()}",
        [
            f"VALIDATION-TXN-{uuid4()}"
            for _ in range(transaction_count)
        ],
    )

    with session_factory() as db:
        request = PaymentIngestionRequest.model_validate(
            payload
        )

        result = PaymentIngestionService(db).ingest(
            request
        )

        assert result.batch.status == "COMPLETED"
        assert result.batch.accepted_records == (
            transaction_count
        )

        return result.batch.id


def run_validation(session_factory, batch_id):
    with session_factory() as db:
        db.execute(
            text("SET LOCAL lock_timeout = '15s'")
        )

        db.execute(
            text("SET LOCAL statement_timeout = '30s'")
        )

        service = TransactionValidationService(db)

        return service.run_batch(batch_id)


def assert_validation_integrity(
    session_factory,
    batch_id,
    expected_run_count,
    expected_transaction_count,
):
    with session_factory() as db:
        repository = ValidationRepository(db)

        runs = list(
            db.scalars(
                select(TransactionValidationRun)
                .where(
                    TransactionValidationRun.batch_id
                    == batch_id
                )
                .order_by(
                    TransactionValidationRun.started_at.asc(),
                    TransactionValidationRun.created_at.asc(),
                    TransactionValidationRun.id.asc(),
                )
            ).all()
        )

        transactions = list(
            db.scalars(
                select(RawTransaction).where(
                    RawTransaction.batch_id == batch_id
                )
            ).all()
        )

        assert len(runs) == expected_run_count

        assert len(transactions) == (
            expected_transaction_count
        )

        transaction_ids = {
            transaction.id
            for transaction in transactions
        }

        expected_result_keys = {
            (transaction_id, rule_code)
            for transaction_id in transaction_ids
            for rule_code in EXPECTED_RULE_CODES
        }

        assert all(
            transaction.validation_status == "VALIDATED"
            for transaction in transactions
        )

        for run in runs:
            assert run.status == "COMPLETED"

            assert run.total_transactions == (
                expected_transaction_count
            )

            assert run.valid_transactions == (
                expected_transaction_count
            )

            assert run.invalid_transactions == 0

            assert run.completed_at is not None
            assert run.started_at <= run.completed_at

            results = (
                repository.get_validation_results_by_run(
                    run.id
                )
            )

            assert len(results) == (
                expected_transaction_count
                * len(EXPECTED_RULE_CODES)
            )

            actual_result_keys = {
                (result.transaction_id, result.rule_code)
                for result in results
            }

            assert actual_result_keys == expected_result_keys

            assert all(
                result.status == "PASSED"
                for result in results
            )

        # Same-batch validation runs must not overlap.
        for previous_run, next_run in zip(
            runs,
            runs[1:],
        ):
            assert (
                previous_run.completed_at
                <= next_run.started_at
            )

        latest_run = (
            repository.get_latest_validation_run_by_batch(
                batch_id
            )
        )

        assert latest_run is not None
        assert latest_run.id == runs[-1].id

        # Verify complete transaction-level history.
        for transaction in transactions:
            history = (
                repository.get_validation_results_by_transaction(
                    transaction.id
                )
            )

            assert len(history) == (
                expected_run_count
                * len(EXPECTED_RULE_CODES)
            )

            for index, run in enumerate(reversed(runs)):
                start = index * len(EXPECTED_RULE_CODES)
                end = start + len(EXPECTED_RULE_CODES)

                assert all(
                    result.run_id == run.id
                    for result in history[start:end]
                )


# --------------------------------------------------
# SAME-BATCH CONCURRENT VALIDATION
# --------------------------------------------------

def test_concurrent_validation_same_batch(
    concurrency_session_factory,
    concurrency_source_system_id,
):
    batch_id = create_committed_batch(
        concurrency_session_factory,
        concurrency_source_system_id,
        transaction_count=2,
    )

    runs = execute_concurrently(
        operation=lambda _: run_validation(
            concurrency_session_factory,
            batch_id,
        ),
        workers=2,
    )

    assert len(runs) == 2

    assert len({run.id for run in runs}) == 2

    assert all(
        run.status == "COMPLETED"
        for run in runs
    )

    assert_validation_integrity(
        concurrency_session_factory,
        batch_id,
        expected_run_count=2,
        expected_transaction_count=2,
    )


def test_concurrent_validation_multiple_workers(
    concurrency_session_factory,
    concurrency_source_system_id,
):
    batch_id = create_committed_batch(
        concurrency_session_factory,
        concurrency_source_system_id,
        transaction_count=3,
    )

    runs = execute_concurrently(
        operation=lambda _: run_validation(
            concurrency_session_factory,
            batch_id,
        ),
        workers=5,
    )

    assert len(runs) == 5

    assert len({run.id for run in runs}) == 5

    assert all(
        run.status == "COMPLETED"
        for run in runs
    )

    assert_validation_integrity(
        concurrency_session_factory,
        batch_id,
        expected_run_count=5,
        expected_transaction_count=3,
    )


# --------------------------------------------------
# EXPLICIT POSTGRESQL LOCK VERIFICATION
# --------------------------------------------------

def test_validation_waits_for_existing_batch_lock(
    concurrency_session_factory,
    concurrency_source_system_id,
):
    batch_id = create_committed_batch(
        concurrency_session_factory,
        concurrency_source_system_id,
        transaction_count=1,
    )

    worker_pid_queue = Queue()

    def validation_worker():
        with concurrency_session_factory() as db:
            db.execute(
                text("SET LOCAL lock_timeout = '15s'")
            )

            db.execute(
                text("SET LOCAL statement_timeout = '30s'")
            )

            worker_pid = db.scalar(
                text("SELECT pg_backend_pid()")
            )

            worker_pid_queue.put(worker_pid)

            return TransactionValidationService(
                db
            ).run_batch(batch_id)

    with ThreadPoolExecutor(max_workers=1) as executor:
        with concurrency_session_factory() as lock_db:
            repository = ValidationRepository(lock_db)

            locked_batch = (
                repository.get_batch_by_id_for_update(
                    batch_id
                )
            )

            assert locked_batch is not None

            lock_holder_pid = lock_db.scalar(
                text("SELECT pg_backend_pid()")
            )

            future = executor.submit(validation_worker)

            try:
                worker_pid = worker_pid_queue.get(
                    timeout=5
                )

                assert worker_pid != lock_holder_pid

                deadline = monotonic() + 5
                lock_contention_detected = False

                with concurrency_session_factory() as observer:
                    while monotonic() < deadline:
                        blocking_pids = observer.scalar(
                            text(
                                "SELECT pg_blocking_pids(:pid)"
                            ),
                            {"pid": worker_pid},
                        )

                        if lock_holder_pid in blocking_pids:
                            lock_contention_detected = True
                            break

                        sleep(0.02)

                assert lock_contention_detected, (
                    "Expected the validation worker to wait "
                    "for the existing ingestion batch lock."
                )

                assert not future.done()

            finally:
                # Always release the lock, even if an
                # assertion fails.
                lock_db.rollback()

        run = future.result(timeout=30)

    assert run.status == "COMPLETED"

    assert_validation_integrity(
        concurrency_session_factory,
        batch_id,
        expected_run_count=1,
        expected_transaction_count=1,
    )


# --------------------------------------------------
# DIFFERENT-BATCH CONCURRENT VALIDATION
# --------------------------------------------------

def test_concurrent_validation_different_batches(
    concurrency_session_factory,
    concurrency_source_system_id,
    monkeypatch,
):
    batch_ids = [
        create_committed_batch(
            concurrency_session_factory,
            concurrency_source_system_id,
            transaction_count=2,
        )
        for _ in range(2)
    ]

    # Both workers must reach this barrier after
    # acquiring their respective batch locks.
    lock_acquired_barrier = Barrier(2)

    original_get_batch = (
        ValidationRepository.get_batch_by_id_for_update
    )

    def synchronized_get_batch(repository, batch_id):
        batch = original_get_batch(
            repository,
            batch_id,
        )

        assert batch is not None

        lock_acquired_barrier.wait(timeout=10)

        return batch

    monkeypatch.setattr(
        ValidationRepository,
        "get_batch_by_id_for_update",
        synchronized_get_batch,
    )

    runs = execute_concurrently(
        operation=lambda index: run_validation(
            concurrency_session_factory,
            batch_ids[index],
        ),
        workers=2,
    )

    assert len(runs) == 2

    assert len({run.id for run in runs}) == 2

    assert {
        run.batch_id
        for run in runs
    } == set(batch_ids)

    assert all(
        run.status == "COMPLETED"
        for run in runs
    )

    for batch_id in batch_ids:
        assert_validation_integrity(
            concurrency_session_factory,
            batch_id,
            expected_run_count=1,
            expected_transaction_count=2,
        )
