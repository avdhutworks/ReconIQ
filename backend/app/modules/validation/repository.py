
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ingestion_batch import IngestionBatch
from app.models.raw_transaction import RawTransaction
from app.models.source_system import SourceSystem
from app.models.transaction_validation_run import TransactionValidationRun
from app.models.transaction_validation_result import TransactionValidationResult

from app.modules.validation.rules import ValidationOutcome


class ValidationRepository:

    def __init__(self, db: Session):
        self.db = db

    # --------------------------------------------------
    # INGESTION BATCH
    # --------------------------------------------------

    def get_batch_by_id(
        self,
        batch_id: UUID,
    ) -> IngestionBatch | None:

        statement = select(IngestionBatch).where(
            IngestionBatch.id == batch_id
        )

        return self.db.scalar(statement)


    def get_batch_by_id_for_update(
    self,
    batch_id: UUID,
    ) -> IngestionBatch | None:
        statement = (
            select(IngestionBatch)
            .where(IngestionBatch.id == batch_id)
            .with_for_update()
        )
        return self.db.scalar(statement)


    # --------------------------------------------------
    # SOURCE SYSTEM
    # --------------------------------------------------

    def get_source_system(
        self,
        source_system_id: UUID,
    ) -> SourceSystem | None:

        statement = select(SourceSystem).where(
            SourceSystem.id == source_system_id
        )

        return self.db.scalar(statement)

    # --------------------------------------------------
    # RAW TRANSACTIONS
    # --------------------------------------------------

    def get_transactions_by_batch(
        self,
        batch_id: UUID,
    ) -> list[RawTransaction]:

        statement = (
            select(RawTransaction)
            .where(RawTransaction.batch_id == batch_id)
            .order_by(RawTransaction.received_at.asc())
        )

        return list(self.db.scalars(statement).all())

    def get_raw_transaction_by_id(
        self,
        transaction_id: UUID,
    ) -> RawTransaction | None:

        statement = select(RawTransaction).where(
            RawTransaction.id == transaction_id
        )

        return self.db.scalar(statement)

    def update_transaction_validation_status(
        self,
        transaction: RawTransaction,
        status: str,
    ) -> RawTransaction:

        transaction.validation_status = status

        return transaction

    # --------------------------------------------------
    # VALIDATION RUNS
    # --------------------------------------------------


    def create_validation_run(
        self,
        batch_id: UUID,
    ) -> TransactionValidationRun:

        current_time = datetime.now(timezone.utc)

        validation_run = TransactionValidationRun(
            batch_id=batch_id,
            status="RUNNING",
            total_transactions=0,
            valid_transactions=0,
            invalid_transactions=0,
            started_at=current_time,
            created_at=current_time,
        )

        self.db.add(validation_run)
        self.db.flush()

        return validation_run


    def complete_validation_run(
        self,
        validation_run: TransactionValidationRun,
        total_transactions: int,
        valid_transactions: int,
        invalid_transactions: int,
    ) -> TransactionValidationRun:

        validation_run.status = "COMPLETED"
        validation_run.total_transactions = total_transactions
        validation_run.valid_transactions = valid_transactions
        validation_run.invalid_transactions = invalid_transactions
        validation_run.completed_at = datetime.now(timezone.utc)

        self.db.flush()

        return validation_run

    def fail_validation_run(
        self,
        validation_run: TransactionValidationRun,
    ) -> TransactionValidationRun:

        validation_run.status = "FAILED"
        validation_run.completed_at = datetime.now(timezone.utc)

        self.db.flush()

        return validation_run


    def get_latest_validation_run_by_batch(
        self,
        batch_id: UUID,
    ) -> TransactionValidationRun | None:

        statement = (
            select(TransactionValidationRun)
            .where(
                TransactionValidationRun.batch_id == batch_id
            )
            .order_by(
                TransactionValidationRun.started_at.desc(),
                TransactionValidationRun.created_at.desc(),
                TransactionValidationRun.id.desc(),
            )
            .limit(1)
        )

        return self.db.scalar(statement)


    # --------------------------------------------------
    # VALIDATION RESULTS
    # --------------------------------------------------

    def create_validation_results(
        self,
        run_id: UUID,
        transaction_id: UUID,
        outcomes: list[ValidationOutcome],
    ) -> list[TransactionValidationResult]:

        results = [
            TransactionValidationResult(
                run_id=run_id,
                transaction_id=transaction_id,
                rule_code=outcome.rule_code,
                status=outcome.status,
                message=outcome.message,
            )
            for outcome in outcomes
        ]

        self.db.add_all(results)

        return results

    def get_validation_results_by_run(
        self,
        run_id: UUID,
    ) -> list[TransactionValidationResult]:

        statement = (
            select(TransactionValidationResult)
            .where(TransactionValidationResult.run_id == run_id)
            .order_by(
                TransactionValidationResult.transaction_id,
                TransactionValidationResult.rule_code,
            )
        )

        return list(self.db.scalars(statement).all())


    def get_validation_results_by_transaction(
        self,
        transaction_id: UUID,
    ) -> list[TransactionValidationResult]:

        statement = (
            select(TransactionValidationResult)
            .join(
                TransactionValidationRun,
                TransactionValidationResult.run_id
                == TransactionValidationRun.id,
            )
            .where(
                TransactionValidationResult.transaction_id
                == transaction_id
            )
            .order_by(
                TransactionValidationRun.started_at.desc(),
                TransactionValidationRun.created_at.desc(),
                TransactionValidationRun.id.desc(),
                TransactionValidationResult.rule_code.asc(),
            )
        )

        return list(self.db.scalars(statement).all())
