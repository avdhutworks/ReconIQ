
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.models.ingestion_batch import IngestionBatch


VALIDATION_BASE_URL = "/api/v1/validation"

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

def create_source_system(client):
    response = client.post(
        "/api/v1/source-systems",
        json={
            "code": f"VALIDATION_{uuid4().hex[:8]}",
            "name": "Validation API Test Gateway",
            "description": "Automated validation API test",
        },
    )

    assert response.status_code == 201

    return response.json()["id"]


def create_transaction(
    transaction_id=None,
    amount="1500.00",
    currency="INR",
    transaction_type="PAYMENT",
):
    transaction_id = (
        transaction_id or f"TXN-{uuid4().hex[:12]}"
    )

    return {
        "external_transaction_id": transaction_id,
        "amount": amount,
        "currency": currency,
        "transaction_type": transaction_type,
        "transaction_timestamp": (
            "2026-12-26T10:30:00+05:30"
        ),
        "raw_payload": {
            "gateway_reference": f"GW-{transaction_id}",
            "merchant_id": "MERCHANT-TEST-001",
            "payment_method": "UPI",
            "gateway_status": "SUCCESS",
        },
    }


def ingest_transactions(
    client,
    transactions=None,
    source_id=None,
):
    if source_id is None:
        source_id = create_source_system(client)

    if transactions is None:
        transactions = [create_transaction()]

    response = client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system_id": source_id,
            "idempotency_key": (
                f"VALIDATION-BATCH-{uuid4().hex[:12]}"
            ),
            "transactions": transactions,
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["status"] == "COMPLETED"
    assert data["accepted_records"] == len(transactions)

    return data


def run_validation(client, batch_id):
    response = client.post(
        f"{VALIDATION_BASE_URL}/batches/{batch_id}/run"
    )

    assert response.status_code == 201

    return response.json()


def get_validation_summary(client, batch_id):
    response = client.get(
        f"{VALIDATION_BASE_URL}/batches/{batch_id}/summary"
    )

    assert response.status_code == 200

    return response.json()


def get_transaction_validation(client, transaction_id):
    response = client.get(
        f"{VALIDATION_BASE_URL}/transactions/{transaction_id}"
    )

    assert response.status_code == 200

    return response.json()


def assert_completed_run(
    run,
    batch_id,
    total,
    valid,
    invalid,
):
    assert run["id"]
    assert run["batch_id"] == batch_id
    assert run["status"] == "COMPLETED"

    assert run["total_transactions"] == total
    assert run["valid_transactions"] == valid
    assert run["invalid_transactions"] == invalid

    assert total == valid + invalid

    assert run["started_at"] is not None
    assert run["completed_at"] is not None
    assert run["created_at"] is not None


# --------------------------------------------------
# POST /validation/batches/{batch_id}/run
# --------------------------------------------------

def test_validate_valid_batch_api(client):
    ingestion = ingest_transactions(
        client,
        transactions=[
            create_transaction(amount="1500.00"),
            create_transaction(amount="2500.00"),
        ],
    )

    batch_id = ingestion["id"]

    run = run_validation(client, batch_id)

    assert_completed_run(
        run,
        batch_id,
        total=2,
        valid=2,
        invalid=0,
    )

    for transaction in ingestion["transactions"]:
        details = get_transaction_validation(
            client,
            transaction["id"],
        )

        assert details["validation_status"] == "VALIDATED"


def test_validate_invalid_batch_api(client):
    ingestion = ingest_transactions(
        client,
        transactions=[
            create_transaction(amount="0"),
            create_transaction(amount="-500.00"),
        ],
    )

    batch_id = ingestion["id"]

    run = run_validation(client, batch_id)

    assert_completed_run(
        run,
        batch_id,
        total=2,
        valid=0,
        invalid=2,
    )

    for transaction in ingestion["transactions"]:
        details = get_transaction_validation(
            client,
            transaction["id"],
        )

        assert details["validation_status"] == "INVALID"


def test_validate_mixed_batch_api(client):
    ingestion = ingest_transactions(
        client,
        transactions=[
            create_transaction(
                transaction_id="VALID-TXN",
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

    batch_id = ingestion["id"]

    run = run_validation(client, batch_id)

    assert_completed_run(
        run,
        batch_id,
        total=3,
        valid=1,
        invalid=2,
    )

    statuses = {}

    for transaction in ingestion["transactions"]:
        details = get_transaction_validation(
            client,
            transaction["id"],
        )

        statuses[
            details["external_transaction_id"]
        ] = details["validation_status"]

    assert statuses == {
        "VALID-TXN": "VALIDATED",
        "INVALID-AMOUNT": "INVALID",
        "INVALID-CURRENCY": "INVALID",
    }


def test_revalidate_batch_api(client):
    ingestion = ingest_transactions(client)

    batch_id = ingestion["id"]

    first_run = run_validation(client, batch_id)
    second_run = run_validation(client, batch_id)

    assert first_run["id"] != second_run["id"]

    assert_completed_run(
        first_run,
        batch_id,
        total=1,
        valid=1,
        invalid=0,
    )

    assert_completed_run(
        second_run,
        batch_id,
        total=1,
        valid=1,
        invalid=0,
    )


def test_validate_nonexistent_batch_api(client):
    response = client.post(
        f"{VALIDATION_BASE_URL}/batches/{uuid4()}/run"
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Ingestion batch does not exist."
    )


def test_validate_incomplete_batch_api(client, db):
    ingestion = ingest_transactions(client)

    batch_id = ingestion["id"]

    batch = db.get(
        IngestionBatch,
        UUID(batch_id),
    )

    assert batch is not None

    batch.status = "PROCESSING"
    db.commit()

    response = client.post(
        f"{VALIDATION_BASE_URL}/batches/{batch_id}/run"
    )

    assert response.status_code == 409

    assert response.json()["detail"] == (
        "Only completed ingestion batches can be validated."
    )

    summary = get_validation_summary(client, batch_id)

    assert summary["latest_run"] is None

    transaction_id = ingestion["transactions"][0]["id"]

    details = get_transaction_validation(
        client,
        transaction_id,
    )

    assert details["validation_status"] == "PENDING"


def test_validate_batch_invalid_uuid_api(client):
    response = client.post(
        f"{VALIDATION_BASE_URL}/batches/invalid-uuid/run"
    )

    assert response.status_code == 422


# --------------------------------------------------
# GET /validation/batches/{batch_id}/summary
# --------------------------------------------------

def test_get_pending_batch_validation_summary_api(client):
    ingestion = ingest_transactions(client)

    batch_id = ingestion["id"]

    summary = get_validation_summary(client, batch_id)

    assert summary["batch_id"] == batch_id
    assert summary["latest_run"] is None


def test_get_completed_batch_validation_summary_api(client):
    ingestion = ingest_transactions(client)

    batch_id = ingestion["id"]

    run = run_validation(client, batch_id)

    summary = get_validation_summary(client, batch_id)

    assert summary["batch_id"] == batch_id
    assert summary["latest_run"] == run

    assert_completed_run(
        summary["latest_run"],
        batch_id,
        total=1,
        valid=1,
        invalid=0,
    )


def test_get_latest_validation_run_summary_api(client):
    source_id = create_source_system(client)

    ingestion = ingest_transactions(
        client,
        source_id=source_id,
    )

    batch_id = ingestion["id"]

    first_run = run_validation(client, batch_id)

    deactivate_response = client.patch(
        f"/api/v1/source-systems/{source_id}/deactivate"
    )

    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["is_active"] is False

    second_run = run_validation(client, batch_id)

    summary = get_validation_summary(client, batch_id)

    assert first_run["id"] != second_run["id"]

    assert first_run["valid_transactions"] == 1
    assert first_run["invalid_transactions"] == 0

    assert second_run["valid_transactions"] == 0
    assert second_run["invalid_transactions"] == 1

    assert summary["latest_run"] == second_run


def test_get_failed_validation_run_summary_api(
    client,
    monkeypatch,
):
    ingestion = ingest_transactions(client)

    batch_id = ingestion["id"]

    def failing_validator(context):
        raise RuntimeError(
            "Simulated validation API failure"
        )

    monkeypatch.setattr(
        "app.modules.validation.service.validate_transaction",
        failing_validator,
    )

    # Disable exception propagation to verify the actual
    # HTTP 500 response returned by the application.
    with TestClient(
        client.app,
        raise_server_exceptions=False,
    ) as error_client:

        response = error_client.post(
            f"{VALIDATION_BASE_URL}/batches/{batch_id}/run"
        )

        assert response.status_code == 500

    summary = get_validation_summary(client, batch_id)

    failed_run = summary["latest_run"]

    assert failed_run is not None
    assert failed_run["batch_id"] == batch_id
    assert failed_run["status"] == "FAILED"

    assert failed_run["total_transactions"] == 0
    assert failed_run["valid_transactions"] == 0
    assert failed_run["invalid_transactions"] == 0

    assert failed_run["started_at"] is not None
    assert failed_run["completed_at"] is not None

    transaction_id = ingestion["transactions"][0]["id"]

    details = get_transaction_validation(
        client,
        transaction_id,
    )

    assert details["validation_status"] == "PENDING"
    assert details["validation_results"] == []


def test_get_nonexistent_batch_validation_summary_api(client):
    response = client.get(
        f"{VALIDATION_BASE_URL}/batches/{uuid4()}/summary"
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Ingestion batch not found."
    )


def test_get_batch_summary_invalid_uuid_api(client):
    response = client.get(
        f"{VALIDATION_BASE_URL}/batches/invalid-uuid/summary"
    )

    assert response.status_code == 422


# --------------------------------------------------
# GET /validation/transactions/{transaction_id}
# --------------------------------------------------

def test_get_pending_transaction_validation_api(client):
    ingestion = ingest_transactions(
        client,
        transactions=[
            create_transaction(
                transaction_id="PENDING-TXN",
                amount="1500.00",
            )
        ],
    )

    transaction_id = ingestion["transactions"][0]["id"]

    details = get_transaction_validation(
        client,
        transaction_id,
    )

    assert details["id"] == transaction_id
    assert details["batch_id"] == ingestion["id"]

    assert details["source_system_id"] == (
        ingestion["source_system_id"]
    )

    assert details["external_transaction_id"] == "PENDING-TXN"
    assert Decimal(details["amount"]) == Decimal("1500.00")
    assert details["currency"] == "INR"
    assert details["transaction_type"] == "PAYMENT"

    assert details["transaction_timestamp"] is not None
    assert details["received_at"] is not None

    assert details["validation_status"] == "PENDING"
    assert details["validation_results"] == []


def test_get_validated_transaction_details_api(client):
    ingestion = ingest_transactions(client)

    batch_id = ingestion["id"]
    transaction_id = ingestion["transactions"][0]["id"]

    run = run_validation(client, batch_id)

    details = get_transaction_validation(
        client,
        transaction_id,
    )

    assert details["id"] == transaction_id
    assert details["validation_status"] == "VALIDATED"

    results = details["validation_results"]

    assert len(results) == 6

    assert {
        result["rule_code"]
        for result in results
    } == EXPECTED_RULE_CODES

    for result in results:
        assert result["id"]
        assert result["run_id"] == run["id"]
        assert result["transaction_id"] == transaction_id
        assert result["status"] == "PASSED"
        assert result["message"]
        assert result["created_at"] is not None


def test_get_invalid_transaction_details_api(client):
    ingestion = ingest_transactions(
        client,
        transactions=[
            create_transaction(
                amount="-500.00",
                currency="XYZ",
            )
        ],
    )

    batch_id = ingestion["id"]
    transaction_id = ingestion["transactions"][0]["id"]

    run = run_validation(client, batch_id)

    details = get_transaction_validation(
        client,
        transaction_id,
    )

    assert details["validation_status"] == "INVALID"

    results = details["validation_results"]

    assert len(results) == 6

    assert {
        result["rule_code"]
        for result in results
    } == EXPECTED_RULE_CODES

    failed_rules = {
        result["rule_code"]
        for result in results
        if result["status"] == "FAILED"
    }

    assert failed_rules == {
        "TXN_AMOUNT_POSITIVE",
        "TXN_CURRENCY_SUPPORTED",
    }

    assert sum(
        result["status"] == "PASSED"
        for result in results
    ) == 4

    assert all(
        result["run_id"] == run["id"]
        for result in results
    )


def test_get_transaction_validation_history_api(client):
    source_id = create_source_system(client)

    ingestion = ingest_transactions(
        client,
        source_id=source_id,
    )

    batch_id = ingestion["id"]
    transaction_id = ingestion["transactions"][0]["id"]

    first_run = run_validation(client, batch_id)

    first_details = get_transaction_validation(
        client,
        transaction_id,
    )

    assert first_details["validation_status"] == "VALIDATED"

    deactivate_response = client.patch(
        f"/api/v1/source-systems/{source_id}/deactivate"
    )

    assert deactivate_response.status_code == 200

    second_run = run_validation(client, batch_id)

    details = get_transaction_validation(
        client,
        transaction_id,
    )

    assert details["validation_status"] == "INVALID"

    results = details["validation_results"]

    assert len(results) == 12

    latest_results = results[:6]
    previous_results = results[6:]

    assert all(
        result["run_id"] == second_run["id"]
        for result in latest_results
    )

    assert all(
        result["run_id"] == first_run["id"]
        for result in previous_results
    )

    assert {
        result["rule_code"]
        for result in latest_results
        if result["status"] == "FAILED"
    } == {"TXN_SOURCE_ACTIVE"}

    assert all(
        result["status"] == "PASSED"
        for result in previous_results
    )

    # Verify that historical results were not modified.
    assert previous_results == (
        first_details["validation_results"]
    )


def test_get_nonexistent_transaction_validation_api(client):
    response = client.get(
        f"{VALIDATION_BASE_URL}/transactions/{uuid4()}"
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Raw transaction not found."
    )


def test_get_transaction_validation_invalid_uuid_api(client):
    response = client.get(
        f"{VALIDATION_BASE_URL}/transactions/invalid-uuid"
    )

    assert response.status_code == 422
