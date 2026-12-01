from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.ingestion.repository import IngestionRepository
from app.modules.ingestion.schemas import (
    IngestionBatchDetailResponse,
    PaginatedIngestionBatchResponse,
    PaginatedRawTransactionResponse,
    RawTransactionResponse,
    PaymentIngestionRequest,
)
from app.modules.ingestion.service import (
    PaymentIngestionService,
    SourceSystemNotFoundError,
    SourceSystemInactiveError,
    IdempotencyConflictError,
)

router = APIRouter(prefix="/api/v1", tags=["Payment Ingestion"])


@router.post(
    "/ingestion/batches",
    response_model=IngestionBatchDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit payment transactions",
    description="Ingest a batch atomically with idempotency and duplicate detection.",
)
def create_ingestion_batch(
    request: PaymentIngestionRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    service = PaymentIngestionService(db)
    try:
        result = service.ingest(request)
        if result.is_replay:
            response.status_code = status.HTTP_200_OK
            response.headers["X-Idempotent-Replay"] = "true"
        else:
            response.headers["X-Idempotent-Replay"] = "false"
        return IngestionBatchDetailResponse(
            id=result.batch.id,
            source_system_id=result.batch.source_system_id,
            idempotency_key=result.batch.idempotency_key,
            status=result.batch.status,
            total_records=result.batch.total_records,
            accepted_records=result.batch.accepted_records,
            duplicate_records=result.batch.duplicate_records,
            created_at=result.batch.created_at,
            started_at=result.batch.started_at,
            completed_at=result.batch.completed_at,
            error_message=result.batch.error_message,
            transactions=result.transactions,
        )
    except SourceSystemNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (SourceSystemInactiveError, IdempotencyConflictError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/ingestion/batches", response_model=PaginatedIngestionBatchResponse)
def get_ingestion_batches(
    source_system_id: UUID | None = Query(default=None),
    batch_status: str | None = Query(default=None, alias="status"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    repository = IngestionRepository(db)
    batches, total = repository.get_batches(
        source_system_id=source_system_id,
        offset=offset,
        limit=limit,
        status=batch_status,
    )
    return PaginatedIngestionBatchResponse(
        items=batches, total=total, limit=limit, offset=offset
    )


@router.get(
    "/ingestion/batches/{batch_id}",
    response_model=IngestionBatchDetailResponse,
    summary="Get ingestion batch details",
)
def get_ingestion_batch(batch_id: UUID, db: Session = Depends(get_db)):
    repository = IngestionRepository(db)
    batch = repository.get_batch_by_id(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Ingestion batch not found.")
    return IngestionBatchDetailResponse(
        id=batch.id,
        source_system_id=batch.source_system_id,
        idempotency_key=batch.idempotency_key,
        status=batch.status,
        total_records=batch.total_records,
        accepted_records=batch.accepted_records,
        duplicate_records=batch.duplicate_records,
        created_at=batch.created_at,
        started_at=batch.started_at,
        completed_at=batch.completed_at,
        error_message=batch.error_message,
        transactions=repository.get_transactions_by_batch(batch.id),
    )


@router.get("/raw-transactions", response_model=PaginatedRawTransactionResponse)
def get_raw_transactions(
    source_system_id: UUID | None = Query(default=None),
    batch_id: UUID | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    transactions, total = IngestionRepository(db).get_raw_transactions(
        source_system_id=source_system_id,
        batch_id=batch_id,
        offset=offset,
        limit=limit,
    )
    return PaginatedRawTransactionResponse(
        items=transactions, total=total, limit=limit, offset=offset
    )


@router.get("/raw-transactions/{transaction_id}", response_model=RawTransactionResponse)
def get_raw_transaction(transaction_id: UUID, db: Session = Depends(get_db)):
    transaction = IngestionRepository(db).get_raw_transaction_by_id(transaction_id)
    if transaction is None:
        raise HTTPException(status_code=404, detail="Raw transaction not found.")
    return transaction
