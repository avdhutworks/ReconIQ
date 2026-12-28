
from dataclasses import replace
from datetime import datetime, timezone, tzinfo
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.validation.rules import (
    ValidationContext,
    validate_positive_amount,
    validate_supported_currency,
    validate_transaction_type,
    validate_external_transaction_id,
    validate_transaction_timestamp,
    validate_source_system_active,
    validate_transaction,
)


@pytest.fixture
def valid_context():
    """
    Provide a valid transaction context that individual
    tests can modify to exercise specific validation rules.
    """
    return ValidationContext(
        external_transaction_id="TXN-20261226-001",
        amount=Decimal("1500.00"),
        currency="INR",
        transaction_type="PAYMENT",
        transaction_timestamp=datetime(
            2026, 12, 26, 10, 30,
            tzinfo=timezone.utc,
        ),
        source_system_id=uuid4(),
        source_system_active=True,
    )


# --------------------------------------------------
# Transaction amount validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "amount, expected_status",
    [
        (Decimal("1500.00"), "PASSED"),
        (Decimal("0.000001"), "PASSED"),
        (Decimal("0"), "FAILED"),
        (Decimal("-100.00"), "FAILED"),
        (Decimal("NaN"), "FAILED"),
        (Decimal("Infinity"), "FAILED"),
    ],
)
def test_validate_positive_amount(
    valid_context,
    amount,
    expected_status,
):
    context = replace(valid_context, amount=amount)

    outcome = validate_positive_amount(context)

    assert outcome.rule_code == "TXN_AMOUNT_POSITIVE"
    assert outcome.status == expected_status
    assert outcome.message


# --------------------------------------------------
# Currency validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "currency, expected_status",
    [
        ("INR", "PASSED"),
        ("USD", "PASSED"),
        ("EUR", "PASSED"),
        ("GBP", "PASSED"),
        ("AED", "PASSED"),
        ("SGD", "PASSED"),
        ("JPY", "PASSED"),
        ("AUD", "PASSED"),
        ("CAD", "PASSED"),
        ("XYZ", "FAILED"),
        ("inr", "FAILED"),
        ("", "FAILED"),
    ],
)
def test_validate_supported_currency(
    valid_context,
    currency,
    expected_status,
):
    context = replace(valid_context, currency=currency)

    outcome = validate_supported_currency(context)

    assert outcome.rule_code == "TXN_CURRENCY_SUPPORTED"
    assert outcome.status == expected_status
    assert outcome.message


# --------------------------------------------------
# Transaction type validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "transaction_type, expected_status",
    [
        ("PAYMENT", "PASSED"),
        ("REFUND", "PASSED"),
        ("REVERSAL", "PASSED"),
        ("FEE", "PASSED"),
        ("UNKNOWN", "FAILED"),
        ("payment", "FAILED"),
        ("", "FAILED"),
    ],
)
def test_validate_transaction_type(
    valid_context,
    transaction_type,
    expected_status,
):
    context = replace(
        valid_context,
        transaction_type=transaction_type,
    )

    outcome = validate_transaction_type(context)

    assert outcome.rule_code == "TXN_TYPE_SUPPORTED"
    assert outcome.status == expected_status
    assert outcome.message


# --------------------------------------------------
# External transaction ID validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "external_transaction_id, expected_status",
    [
        ("TXN-001", "PASSED"),
        ("", "FAILED"),
        ("   ", "FAILED"),
    ],
)
def test_validate_external_transaction_id(
    valid_context,
    external_transaction_id,
    expected_status,
):
    context = replace(
        valid_context,
        external_transaction_id=external_transaction_id,
    )

    outcome = validate_external_transaction_id(context)

    assert outcome.rule_code == "TXN_EXTERNAL_ID_VALID"
    assert outcome.status == expected_status
    assert outcome.message


# --------------------------------------------------
# Transaction timestamp validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "timestamp, expected_status",
    [
        (
            datetime(
                2026, 12, 26, 10, 30,
                tzinfo=timezone.utc,
            ),
            "PASSED",
        ),
        (
            datetime(2026, 12, 26, 10, 30),
            "FAILED",
        ),
        (None, "FAILED"),
    ],
)
def test_validate_transaction_timestamp(
    valid_context,
    timestamp,
    expected_status,
):
    context = replace(
        valid_context,
        transaction_timestamp=timestamp,
    )

    outcome = validate_transaction_timestamp(context)

    assert outcome.rule_code == "TXN_TIMESTAMP_VALID"
    assert outcome.status == expected_status
    assert outcome.message


# --------------------------------------------------
# Source system validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "is_active, expected_status",
    [
        (True, "PASSED"),
        (False, "FAILED"),
    ],
)
def test_validate_source_system_active(
    valid_context,
    is_active,
    expected_status,
):
    context = replace(
        valid_context,
        source_system_active=is_active,
    )

    outcome = validate_source_system_active(context)

    assert outcome.rule_code == "TXN_SOURCE_ACTIVE"
    assert outcome.status == expected_status
    assert outcome.message


# --------------------------------------------------
# Complete validation engine
# --------------------------------------------------

def test_validate_transaction_all_rules_pass(valid_context):
    outcomes = validate_transaction(valid_context)

    expected_rule_codes = {
        "TXN_AMOUNT_POSITIVE",
        "TXN_CURRENCY_SUPPORTED",
        "TXN_TYPE_SUPPORTED",
        "TXN_EXTERNAL_ID_VALID",
        "TXN_TIMESTAMP_VALID",
        "TXN_SOURCE_ACTIVE",
    }

    assert len(outcomes) == 6

    assert {
        outcome.rule_code for outcome in outcomes
    } == expected_rule_codes

    assert all(
        outcome.status == "PASSED"
        for outcome in outcomes
    )


def test_validate_transaction_single_rule_failure(
    valid_context,
):
    context = replace(
        valid_context,
        amount=Decimal("0"),
    )

    outcomes = validate_transaction(context)

    failed_rules = {
        outcome.rule_code
        for outcome in outcomes
        if outcome.status == "FAILED"
    }

    assert len(outcomes) == 6

    assert failed_rules == {
        "TXN_AMOUNT_POSITIVE",
    }

    assert sum(
        outcome.status == "PASSED"
        for outcome in outcomes
    ) == 5


def test_validate_transaction_multiple_rule_failures(
    valid_context,
):
    context = replace(
        valid_context,
        amount=Decimal("-100.00"),
        currency="XYZ",
        source_system_active=False,
    )

    outcomes = validate_transaction(context)

    failed_rules = {
        outcome.rule_code
        for outcome in outcomes
        if outcome.status == "FAILED"
    }

    assert len(outcomes) == 6

    assert failed_rules == {
        "TXN_AMOUNT_POSITIVE",
        "TXN_CURRENCY_SUPPORTED",
        "TXN_SOURCE_ACTIVE",
    }

    assert sum(
        outcome.status == "PASSED"
        for outcome in outcomes
    ) == 3


def test_transaction_timestamp_without_utc_offset(
    valid_context,
):
    class MissingOffsetTimezone(tzinfo):
        def utcoffset(self, dt):
            return None

    timestamp = datetime(
        2026,
        12,
        26,
        10,
        30,
        tzinfo=MissingOffsetTimezone(),
    )

    context = replace(
        valid_context,
        transaction_timestamp=timestamp,
    )

    outcome = validate_transaction_timestamp(context)

    assert outcome.rule_code == "TXN_TIMESTAMP_VALID"
    assert outcome.status == "FAILED"

    assert outcome.message == (
        "Transaction timestamp must have a valid UTC offset."
    )
