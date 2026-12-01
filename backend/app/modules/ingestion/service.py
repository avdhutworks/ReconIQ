import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.ingestion_batch import IngestionBatch
from app.models.raw_transaction import RawTransaction
from app.modules.ingestion.repository import IngestionRepository
from app.modules.ingestion.schemas import PaymentIngestionRequest


class SourceSystemNotFoundError(Exception):
    """Raised when the requested source system does not exist."""


class SourceSystemInactiveError(Exception):
    """Raised when an inactive source system submits new data."""


class IdempotencyConflictError(Exception):
    """Raised when an idempotency key is reused with a different payload."""


@dataclass
class IngestionResult:
    batch: IngestionBatch
    transactions: list[RawTransaction]
    is_replay: bool


class PaymentIngestionService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = IngestionRepository(db)

    @staticmethod
    def generate_request_hash(request: PaymentIngestionRequest) -> str:
        request_data = request.model_dump(mode="json")
        canonical_payload = json.dumps(
            request_data, sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    def check_existing_batch(
        self,
        source_system_id: UUID,
        idempotency_key: str,
        request_hash: str,
    ) -> IngestionResult | None:
        existing_batch = self.repository.get_batch_by_idempotency_key(
            source_system_id=source_system_id,
            idempotency_key=idempotency_key,
        )
        if existing_batch is None:
            return None
        if existing_batch.request_hash != request_hash:
            raise IdempotencyConflictError(
                "Idempotency key already exists with a different payload."
            )
        transactions = self.repository.get_transactions_by_batch(existing_batch.id)
        return IngestionResult(existing_batch, transactions, True)

    def ingest(self, request: PaymentIngestionRequest) -> IngestionResult:
        try:
            source_system = self.repository.get_source_system(request.source_system_id)
            if source_system is None:
                raise SourceSystemNotFoundError("Source system does not exist.")

            request_hash = self.generate_request_hash(request)
            replay = self.check_existing_batch(
                request.source_system_id, request.idempotency_key, request_hash
            )
            if replay is not None:
                return replay

            if not source_system.is_active:
                raise SourceSystemInactiveError("Source system is inactive.")

            started_at = datetime.now(timezone.utc)
            batch = self.repository.create_batch_if_not_exists(
                source_system_id=request.source_system_id,
                idempotency_key=request.idempotency_key,
                request_hash=request_hash,
                total_records=len(request.transactions),
            )
            if batch is None:
                replay = self.check_existing_batch(
                    request.source_system_id, request.idempotency_key, request_hash
                )
                if replay is not None:
                    return replay
                raise RuntimeError(
                    "Batch creation conflicted, but the existing batch could not be retrieved."
                )

            batch.status = "PROCESSING"
            batch.started_at = started_at
            self.db.flush()

            transaction_records = [
                transaction.model_dump() for transaction in request.transactions
            ]
            accepted_records = self.repository.insert_raw_transactions(
                batch_id=batch.id,
                source_system_id=request.source_system_id,
                transactions=transaction_records,
            )
            duplicate_records = len(request.transactions) - accepted_records

            self.repository.update_batch_counts(
                batch=batch,
                accepted_records=accepted_records,
                duplicate_records=duplicate_records,
            )
            batch.status = "COMPLETED"
            batch.completed_at = datetime.now(timezone.utc)
            batch.error_message = None

            # Batch and its raw transactions remain one atomic unit.
            self.db.commit()
            self.db.refresh(batch)

            transactions = self.repository.get_transactions_by_batch(batch.id)
            return IngestionResult(batch, transactions, False)
        except Exception:
            self.db.rollback()
            raise
