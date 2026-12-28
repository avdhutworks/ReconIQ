
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Callable
from uuid import UUID
from datetime import datetime

@dataclass(frozen=True)
class ValidationOutcome:
    rule_code: str
    status: str
    message: str


@dataclass(frozen=True)
class ValidationContext:
    external_transaction_id: str
    amount: Decimal
    currency: str
    transaction_type: str
    transaction_timestamp: datetime
    source_system_id: UUID
    source_system_active: bool


@dataclass(frozen=True)
class ValidationRule:
    code: str
    validator: Callable[[ValidationContext], ValidationOutcome]


SUPPORTED_CURRENCIES = frozenset(
    {
        "INR",
        "USD",
        "EUR",
        "GBP",
        "AED",
        "SGD",
        "JPY",
        "AUD",
        "CAD",
    }
)

SUPPORTED_TRANSACTION_TYPES = frozenset(
    {
        "PAYMENT",
        "REFUND",
        "REVERSAL",
        "FEE",
    }
)


def validate_positive_amount(
    context: ValidationContext,
) -> ValidationOutcome:
    try:
        amount = Decimal(context.amount)

        if not amount.is_finite() or amount <= 0:
            raise InvalidOperation

        return ValidationOutcome(
            rule_code="TXN_AMOUNT_POSITIVE",
            status="PASSED",
            message="Transaction amount is positive and valid.",
        )

    except (InvalidOperation, TypeError, ValueError):
        return ValidationOutcome(
            rule_code="TXN_AMOUNT_POSITIVE",
            status="FAILED",
            message="Transaction amount must be greater than zero.",
        )


def validate_supported_currency(
    context: ValidationContext,
) -> ValidationOutcome:
    currency = context.currency

    if currency not in SUPPORTED_CURRENCIES:
        return ValidationOutcome(
            rule_code="TXN_CURRENCY_SUPPORTED",
            status="FAILED",
            message=f"Unsupported currency: {currency}.",
        )

    return ValidationOutcome(
        rule_code="TXN_CURRENCY_SUPPORTED",
        status="PASSED",
        message=f"Currency {currency} is supported.",
    )


def validate_transaction_type(
    context: ValidationContext,
) -> ValidationOutcome:
    transaction_type = context.transaction_type

    if transaction_type not in SUPPORTED_TRANSACTION_TYPES:
        return ValidationOutcome(
            rule_code="TXN_TYPE_SUPPORTED",
            status="FAILED",
            message=f"Unsupported transaction type: {transaction_type}.",
        )

    return ValidationOutcome(
        rule_code="TXN_TYPE_SUPPORTED",
        status="PASSED",
        message=f"Transaction type {transaction_type} is supported.",
    )


def validate_external_transaction_id(
    context: ValidationContext,
) -> ValidationOutcome:
    transaction_id = context.external_transaction_id

    if not transaction_id or not transaction_id.strip():
        return ValidationOutcome(
            rule_code="TXN_EXTERNAL_ID_VALID",
            status="FAILED",
            message="External transaction ID cannot be blank.",
        )

    return ValidationOutcome(
        rule_code="TXN_EXTERNAL_ID_VALID",
        status="PASSED",
        message="External transaction ID is valid.",
    )


def validate_transaction_timestamp(
    context: ValidationContext,
) -> ValidationOutcome:
    timestamp = context.transaction_timestamp

    if timestamp is None or timestamp.tzinfo is None:
        return ValidationOutcome(
            rule_code="TXN_TIMESTAMP_VALID",
            status="FAILED",
            message="Transaction timestamp must include timezone information.",
        )

    if timestamp.utcoffset() is None:
        return ValidationOutcome(
            rule_code="TXN_TIMESTAMP_VALID",
            status="FAILED",
            message="Transaction timestamp must have a valid UTC offset.",
        )

    return ValidationOutcome(
        rule_code="TXN_TIMESTAMP_VALID",
        status="PASSED",
        message="Transaction timestamp is timezone-aware.",
    )


def validate_source_system_active(
    context: ValidationContext,
) -> ValidationOutcome:
    if not context.source_system_active:
        return ValidationOutcome(
            rule_code="TXN_SOURCE_ACTIVE",
            status="FAILED",
            message="Transaction source system is inactive.",
        )

    return ValidationOutcome(
        rule_code="TXN_SOURCE_ACTIVE",
        status="PASSED",
        message="Transaction source system is active.",
    )


VALIDATION_RULES = (
    ValidationRule(
        code="TXN_AMOUNT_POSITIVE",
        validator=validate_positive_amount,
    ),
    ValidationRule(
        code="TXN_CURRENCY_SUPPORTED",
        validator=validate_supported_currency,
    ),
    ValidationRule(
        code="TXN_TYPE_SUPPORTED",
        validator=validate_transaction_type,
    ),
    ValidationRule(
        code="TXN_EXTERNAL_ID_VALID",
        validator=validate_external_transaction_id,
    ),
    ValidationRule(
        code="TXN_TIMESTAMP_VALID",
        validator=validate_transaction_timestamp,
    ),
    ValidationRule(
        code="TXN_SOURCE_ACTIVE",
        validator=validate_source_system_active,
    ),
)


def validate_transaction(
    context: ValidationContext,
) -> list[ValidationOutcome]:
    return [
        rule.validator(context)
        for rule in VALIDATION_RULES
    ]
