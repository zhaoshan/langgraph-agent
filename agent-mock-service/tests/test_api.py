"""agent-mock-service API 测试：账户查询与退款创建/幂等/校验。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main, "DATA_DIR", tmp_path)
    monkeypatch.setattr(main, "AUTH_TOKEN", "")
    return TestClient(main.app)


def test_health_and_account(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    acc = client.get("/accounts/cus_001")
    assert acc.status_code == 200
    body = acc.json()
    assert body["customer_id"] == "cus_001"
    assert {o["order_id"] for o in body["orders"]} >= {"ord_001", "ord_002"}
    assert client.get("/accounts/no_such").status_code == 404


def test_refund_create_validation_and_idempotency(client: TestClient) -> None:
    bad = client.post("/refunds", json={"order_id": "ord_001", "amount": 999})
    assert bad.status_code == 400
    missing = client.post("/refunds", json={"order_id": "ord_missing", "amount": 10})
    assert missing.status_code == 404

    payload = {"order_id": "ord_001", "amount": 100, "reason": "测试退款"}
    headers = {"Idempotency-Key": "e2e-req-1"}
    first = client.post("/refunds", json=payload, headers=headers)
    assert first.status_code == 201
    row = first.json()
    assert row["refund_id"] == "rf_0001" and row["amount"] == 100 and row["status"] == "created"
    again = client.post("/refunds", json=payload, headers=headers)
    assert again.status_code == 201 and again.json()["refund_id"] == row["refund_id"]
    refunds = client.get("/refunds", params={"order_id": "ord_001"}).json()
    assert refunds["count"] == 1
    acc = client.get("/accounts/cus_001").json()
    order = next(o for o in acc["orders"] if o["order_id"] == "ord_001")
    assert order["refunded_amount"] == 100 and order["status"] == "partially_refunded"
