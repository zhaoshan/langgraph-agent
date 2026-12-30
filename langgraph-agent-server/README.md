# langgraph-agent-server（BFF / 元数据服务，:8082）

> 阶段 0 骨架：FastAPI 健康检查 + 测试。阶段 2 起按 DDD 落位
> `app/contexts/{identity,authoring,execution,assets,quality,channels,platform}`。

## 运行

```bash
uv sync
cp ../.env.example .env
.venv/bin/python -m app.main    # http://127.0.0.1:8082/health
.venv/bin/pytest -q
```

端口默认 8082（避开本机 parlant-agent 占用的 8081），可由 `SERVER_PORT` 覆盖。
