import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.transaction_validation_run import TransactionValidationRun

from app.modules.validation.repository import ValidationRepository
from app.modules.validation.rules import (
    ValidationContext,
    validate_transaction,
)

logger = logging.getLogger(__name__)
class ValidationBatchNotFoundError(Exception):
    """Raised when the requested ingestion batch does not exist."""


class ValidationBatchNotReadyError(Exception):
    """Raised when the ingestion batch is not completed."""


class ValidationSourceSystemNotFoundError(Exception):
    """Raised when the batch source system cannot be found."""


class TransactionValidationService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = ValidationRepository(db)

    def run_batch(
        self,
        batch_id: UUID,
    ) -> TransactionValidationRun:

        run_created = False

        try:
            # Lock the batch to serialize validation runs for the same batch.
            batch = self.repository.get_batch_by_id_for_update(batch_id)

            if batch is None:
                raise ValidationBatchNotFoundError(
                    "Ingestion batch does not exist."
                )

            if batch.status != "COMPLETED":
                raise ValidationBatchNotReadyError(
                    "Only completed ingestion batches can be validated."
                )

            # Create a new validation run.
            validation_run = self.repository.create_validation_run(batch_id)
            run_created = True

            # Retrieve transactions belonging to this batch.
            transactions = self.repository.get_transactions_by_batch(batch_id)

            # Retrieve the source system once for the entire batch.
            source_system = self.repository.get_source_system(
                batch.source_system_id
            )

            if source_system is None:
                raise ValidationSourceSystemNotFoundError(
                    "Source system associated with the batch does not exist."
                )

            valid_transactions = 0
            invalid_transactions = 0

            for transaction in transactions:

                context = ValidationContext(
                    external_transaction_id=transaction.external_transaction_id,
                    amount=transaction.amount,
                    currency=transaction.currency,
                    transaction_type=transaction.transaction_type,
                    transaction_timestamp=transaction.transaction_timestamp,
                    source_system_id=transaction.source_system_id,
                    source_system_active=source_system.is_active,
                )

                # Execute all configured validation rules.
                outcomes = validate_transaction(context)

                # A transaction is valid only when every rule passes.
                is_valid = all(
                    outcome.status == "PASSED"
                    for outcome in outcomes
                )

                if is_valid:
                    validation_status = "VALIDATED"
                    valid_transactions += 1
                else:
                    validation_status = "INVALID"
                    invalid_transactions += 1

                # Update the transaction's latest validation status.
                self.repository.update_transaction_validation_status(
                    transaction,
                    validation_status,
                )

                # Persist individual rule outcomes.
                self.repository.create_validation_results(
                    run_id=validation_run.id,
                    transaction_id=transaction.id,
                    outcomes=outcomes,
                )

            # Complete the run and save its summary counters.
            self.repository.complete_validation_run(
                validation_run=validation_run,
                total_transactions=len(transactions),
                valid_transactions=valid_transactions,
                invalid_transactions=invalid_transactions,
            )

            # Commit the run, results and transaction statuses atomically.
            self.db.commit()

            return validation_run

        except Exception:
            # Roll back all processing changes.
            self.db.rollback()

            # Record a failed run separately, after rollback.
            if run_created:
                logger.exception(
                    "Transaction validation failed for batch_id=%s",
                    batch_id,
                )
                self._record_failed_run(batch_id)

            raise

    def _record_failed_run(self, batch_id: UUID) -> None:
        """
        Record a FAILED run in a separate transaction.

        This preserves failure history even when the original
        validation transaction has been rolled back.
        """
        try:
            batch = self.repository.get_batch_by_id_for_update(batch_id)

            if batch is None:
                return

            failed_run = self.repository.create_validation_run(batch_id)

            self.repository.fail_validation_run(failed_run)

            self.db.commit()

        except Exception:
        # Failure recording is best-effort.
            logger.exception(
                "Failed to persist validation failure for batch_id=%s",
                batch_id,
            )

            self.db.rollback()