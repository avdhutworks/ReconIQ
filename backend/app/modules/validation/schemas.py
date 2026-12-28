
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


ValidationRunStatus = Literal["RUNNING", "COMPLETED", "FAILED"]

ValidationResultStatus = Literal["PASSED", "FAILED"]

TransactionValidationStatus = Literal["PENDING", "VALIDATED", "INVALID"]


class ValidationRunResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    status: ValidationRunStatus
    total_transactions: int
    valid_transactions: int
    invalid_transactions: int
    started_at: datetime
    completed_at: datetime | None = None
    created_at: datetime


class ValidationBatchSummaryResponse(BaseModel):

    batch_id: UUID
    latest_run: ValidationRunResponse | None = None


class ValidationRuleResultResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    transaction_id: UUID
    rule_code: str
    status: ValidationResultStatus
    message: str
    created_at: datetime


class TransactionValidationDetailResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    source_system_id: UUID
    external_transaction_id: str
    amount: Decimal
    currency: str
    transaction_type: str
    transaction_timestamp: datetime
    received_at: datetime
    validation_status: TransactionValidationStatus

    # Results from all historical validation runs.
    validation_results: list[ValidationRuleResultResponse]