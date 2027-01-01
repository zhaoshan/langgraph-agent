# agent-mock-service · Agent Studio 通用业务 Mock 服务

用于 `examples/agent-spec.example.json` 端到端演示的第三方业务接口（账户/订单/退款）：

- `GET /health`
- `GET /accounts/{customer_id}` — 客户信息、余额、订单列表（含可退金额）
- `GET /orders/{order_id}` — 订单详情
- `POST /refunds` — 创建退款单（`{order_id, amount, reason}`，支持 `Idempotency-Key` 幂等）
- `GET /refunds?order_id=...` / `GET /refunds/{refund_id}`

种子数据：`data/accounts.json`（首次启动生成）；退款记录写入 `data/refunds.json`。

```bash
cd agent-mock-service
uv sync
.venv/bin/python -m app.main     # http://127.0.0.1:8310/docs
```

配置通过环境变量：`MOCK_HOST`、`MOCK_PORT`、`MOCK_DATA_DIR`、`MOCK_AUTH_TOKEN`（可选鉴权）。
