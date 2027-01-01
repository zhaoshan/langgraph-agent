"""agent-mock-service：通用 Demo 业务 Mock 服务（账户/订单/退款）。

独立 FastAPI 应用，文件存储 JSON（可重启保持）：
- data/accounts.json  客户账户 + 订单（含可退金额）
- data/refunds.json   退款单记录
支持 Idempotency-Key 幂等创建退款；配置从环境变量读取：
MOCK_HOST / MOCK_PORT / MOCK_DATA_DIR / MOCK_AUTH_TOKEN。

运行：
    uv sync && .venv/bin/python -m app.main    # http://127.0.0.1:8310/docs
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field
from uvicorn import run

HOST = os.environ.get("MOCK_HOST", "127.0.0.1")
PORT = int(os.environ.get("MOCK_PORT", "8310"))
DATA_DIR = Path(os.environ.get("MOCK_DATA_DIR", str(Path(__file__).resolve().parents[1] / "data")))
AUTH_TOKEN = os.environ.get("MOCK_AUTH_TOKEN", "").strip()

SEED_ACCOUNTS: list[dict[str, Any]] = [
    {
        "customer_id": "cus_001",
        "name": "张先生",
        "level": "普通会员",
        "status": "active",
        "balance": 1280.5,
        "points": 320,
        "orders": [
            {
                "order_id": "ord_001",
                "product": "智能客服年度套餐",
                "amount": 299.0,
                "paid_amount": 299.0,
                "refunded_amount": 0.0,
                "status": "paid",
                "created_at": "2026-01-01T08:00:00Z",
            },
            {
                "order_id": "ord_002",
                "product": "增值服务包（季度）",
                "amount": 129.0,
                "paid_amount": 129.0,
                "refunded_amount": 0.0,
                "status": "paid",
                "created_at": "2026-01-02T09:30:00Z",
            },
        ],
    },
    {
        "customer_id": "cus_002",
        "name": "李女士",
        "level": "VIP 会员",
        "status": "active",
        "balance": 5860.0,
        "points": 1680,
        "orders": [
            {
                "order_id": "ord_003",
                "product": "企业版服务年费",
                "amount": 599.0,
                "paid_amount": 599.0,
                "refunded_amount": 0.0,
                "status": "paid",
                "created_at": "2026-01-03T10:00:00Z",
            },
        ],
    },
]

_lock = threading.Lock()


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _ensure_file(name: str) -> Path:
    path = DATA_DIR / name
    if not path.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        seed = SEED_ACCOUNTS if name == "accounts.json" else []
        path.write_text(json.dumps(seed, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _load(name: str) -> list[dict[str, Any]]:
    with _lock:
        return json.loads(_ensure_file(name).read_text(encoding="utf-8"))


def _save(name: str, rows: list[dict[str, Any]]) -> None:
    with _lock:
        _ensure_file(name).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def _find_order(accounts: list[dict[str, Any]], order_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    for account in accounts:
        for order in account.get("orders", []):
            if order.get("order_id") == order_id:
                return account, order
    return None


class RefundBody(BaseModel):
    order_id: str = Field(min_length=1, max_length=128)
    amount: float = Field(..., gt=0)
    reason: str = Field(default="", max_length=500)


app = FastAPI(title="agent-mock-service", version="0.1.0", description="Agent Studio 通用业务 Mock 服务（账户/订单/退款）")


@app.middleware("http")
async def auth_middleware(request: Request, call_next: Any) -> Any:
    if AUTH_TOKEN and request.url.path not in {"/health", "/docs", "/openapi.json", "/redoc"}:
        auth = request.headers.get("authorization", "")
        if auth != f"Bearer {AUTH_TOKEN}":
            raise HTTPException(status_code=401, detail="Unauthorized")
    return await call_next(request)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "agent-mock-service"}


@app.get("/accounts/{customer_id}")
def get_account(customer_id: str) -> dict[str, Any]:
    accounts = _load("accounts.json")
    for account in accounts:
        if account.get("customer_id") == customer_id:
            return account
    raise HTTPException(status_code=404, detail=f"账户不存在: {customer_id}")


@app.get("/orders/{order_id}")
def get_order(order_id: str) -> dict[str, Any]:
    accounts = _load("accounts.json")
    found = _find_order(accounts, order_id)
    if not found:
        raise HTTPException(status_code=404, detail=f"订单不存在: {order_id}")
    account, order = found
    return {"customer_id": account["customer_id"], **order}


@app.post("/refunds", status_code=201)
def create_refund(body: RefundBody, idempotency_key: str = Header(default="", alias="Idempotency-Key")) -> dict[str, Any]:
    with _lock:
        accounts = json.loads(_ensure_file("accounts.json").read_text(encoding="utf-8"))
        refunds = json.loads(_ensure_file("refunds.json").read_text(encoding="utf-8"))
        key = idempotency_key.strip()
        if key:
            existing = next((r for r in refunds if r.get("idempotency_key") == key), None)
            if existing:
                return existing
        found = _find_order(accounts, body.order_id)
        if not found:
            raise HTTPException(status_code=404, detail=f"订单不存在: {body.order_id}")
        account, order = found
        refundable = round(float(order.get("paid_amount", 0)) - float(order.get("refunded_amount", 0)), 2)
        if body.amount > refundable + 1e-6:
            raise HTTPException(status_code=400, detail=f"退款金额超过可退金额 {refundable}")
        refund_id = f"rf_{len(refunds) + 1:04d}"
        row = {
            "refund_id": refund_id,
            "customer_id": account["customer_id"],
            "order_id": body.order_id,
            "amount": round(float(body.amount), 2),
            "reason": body.reason,
            "status": "created",
            "idempotency_key": key,
            "created_at": _now(),
        }
        order["refunded_amount"] = round(float(order.get("refunded_amount", 0)) + row["amount"], 2)
        order["status"] = "refunded" if order["refunded_amount"] >= float(order.get("paid_amount", 0)) - 1e-6 else "partially_refunded"
        refunds.append(row)
        _ensure_file("accounts.json").write_text(json.dumps(accounts, ensure_ascii=False, indent=2), encoding="utf-8")
        _ensure_file("refunds.json").write_text(json.dumps(refunds, ensure_ascii=False, indent=2), encoding="utf-8")
        return row


@app.get("/refunds")
def list_refunds(order_id: str = "") -> dict[str, Any]:
    rows = _load("refunds.json")
    if order_id:
        rows = [r for r in rows if r.get("order_id") == order_id]
    return {"refunds": rows, "count": len(rows)}


@app.get("/refunds/{refund_id}")
def get_refund(refund_id: str) -> dict[str, Any]:
    rows = _load("refunds.json")
    for row in rows:
        if row.get("refund_id") == refund_id:
            return row
    raise HTTPException(status_code=404, detail=f"退款单不存在: {refund_id}")


def main() -> None:
    run("app.main:app", host=HOST, port=PORT, reload=False)


if __name__ == "__main__":
    main()
