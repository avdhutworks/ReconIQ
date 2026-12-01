def test_successful_batch_persists_audit_timestamps(client):
    from uuid import uuid4

    source_response = client.post(
        "/api/v1/source-systems",
        json={
            "code": f"AUDIT_{uuid4().hex[:8]}",
            "name": "Audit Test Source",
            "description": "Audit timestamp test",
        },
    )
    assert source_response.status_code == 201
    source_id = source_response.json()["id"]

    response = client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system_id": source_id,
            "idempotency_key": f"AUDIT-BATCH-{uuid4().hex}",
            "transactions": [{
                "external_transaction_id": f"AUDIT-TXN-{uuid4().hex}",
                "amount": "100.00",
                "currency": "INR",
                "transaction_type": "PAYMENT",
                "transaction_timestamp": "2026-11-24T10:30:00+05:30",
                "raw_payload": {"payment_method": "UPI"},
            }],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "COMPLETED"
    assert body["started_at"] is not None
    assert body["completed_at"] is not None
    assert body["error_message"] is None


def test_batch_list_can_filter_by_status(client):
    from uuid import uuid4

    source_response = client.post(
        "/api/v1/source-systems",
        json={
            "code": f"AUDIT_{uuid4().hex[:8]}",
            "name": "Audit Filter Source",
        },
    )
    source_id = source_response.json()["id"]

    client.post(
        "/api/v1/ingestion/batches",
        json={
            "source_system_id": source_id,
            "idempotency_key": f"AUDIT-FILTER-{uuid4().hex}",
            "transactions": [{
                "external_transaction_id": f"AUDIT-FILTER-TXN-{uuid4().hex}",
                "amount": "10.00",
                "currency": "INR",
                "transaction_type": "PAYMENT",
                "transaction_timestamp": "2026-11-24T10:30:00+05:30",
                "raw_payload": {},
            }],
        },
    )

    response = client.get("/api/v1/ingestion/batches?status=completed")
    assert response.status_code == 200
    assert all(item["status"] == "COMPLETED" for item in response.json()["items"])
