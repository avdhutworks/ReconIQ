
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.modules.validation.repository import ValidationRepository
from app.modules.validation.service import (
    TransactionValidationService,
    ValidationBatchNotFoundError,
    ValidationBatchNotReadyError,
)
from app.modules.validation.schemas import (
    ValidationRunResponse,
    ValidationBatchSummaryResponse,
    TransactionValidationDetailResponse,
    ValidationRuleResultResponse,
)


router = APIRouter(
    prefix="/api/v1",
    tags=["Transaction Validation"],
)


@router.post(
    "/validation/batches/{batch_id}/run",
    response_model=ValidationRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run transaction validation",
    description="Execute all configured validation rules for an ingestion batch.",
)
def run_batch_validation(
    batch_id: UUID,
    db: Session = Depends(get_db),
):
    service = TransactionValidationService(db)

    try:
        return service.run_batch(batch_id)

    except ValidationBatchNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except ValidationBatchNotReadyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get(
    "/validation/batches/{batch_id}/summary",
    response_model=ValidationBatchSummaryResponse,
    summary="Get validation batch summary",
)
def get_validation_batch_summary(
    batch_id: UUID,
    db: Session = Depends(get_db),
):
    repository = ValidationRepository(db)

    batch = repository.get_batch_by_id(batch_id)

    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion batch not found.",
        )

    latest_run = repository.get_latest_validation_run_by_batch(batch_id)

    return ValidationBatchSummaryResponse(
        batch_id=batch_id,
        latest_run=latest_run,
    )


@router.get(
    "/validation/transactions/{transaction_id}",
    response_model=TransactionValidationDetailResponse,
    summary="Get transaction validation details",
)
def get_transaction_validation_details(
    transaction_id: UUID,
    db: Session = Depends(get_db),
):
    repository = ValidationRepository(db)

    transaction = repository.get_raw_transaction_by_id(transaction_id)

    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Raw transaction not found.",
        )

    validation_results = repository.get_validation_results_by_transaction(
        transaction_id
    )

    return TransactionValidationDetailResponse(
        id=transaction.id,
        batch_id=transaction.batch_id,
        source_system_id=transaction.source_system_id,
        external_transaction_id=transaction.external_transaction_id,
        amount=transaction.amount,
        currency=transaction.currency,
        transaction_type=transaction.transaction_type,
        transaction_timestamp=transaction.transaction_timestamp,
        received_at=transaction.received_at,
        validation_status=transaction.validation_status,
        validation_results=[
            ValidationRuleResultResponse.model_validate(result)
            for result in validation_results
        ],
    )