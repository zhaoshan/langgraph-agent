# langgraph-agent-server（BFF / 元数据服务，:8082）

> 阶段 2 已完成：定义层（agents/草稿/版本/发布/回滚/差异/审计/布局）+ 会话代理（threads/runs/SSE 透传 + 台账）+ 阶段 5 评测预留（eval_* 表 + `/api/v1/eval/*`）。
> 分层（DDD）：`app/contexts/{authoring,execution,quality}/{domain,application,infrastructure,presentation}`；`app/boundary/{runtime_client,publish_lock}`；`app/databases/pg.py`；`app/shared/*`。

## 运行

```bash
uv sync
cp ../.env.example .env        # DATABASE_URL / REDIS_URL / RUNTIME_BASE_URL / INTERNAL_TOKEN
.venv/bin/python -m app.main   # http://127.0.0.1:8082/health
```

## 测试与端到端

```bash
.venv/bin/pytest -q                          # 12 passed（需要本地 postgres 5433）
.venv/bin/python scripts/e2e_phase2.py       # 真实 runtime(:8110)+server(:8182) 端到端（AC-P2-01~10）
```

接口清单与 AC 映射见 `../docs/specs/phase2-bff-web.md`。
