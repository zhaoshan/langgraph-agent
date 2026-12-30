# langgraph-agent-runtime（执行引擎，:8010）

> 阶段 0 骨架：FastAPI 健康检查 + LangGraph OSS 核心原语 spikes + 集成测试。
> 阶段 1 起按 DDD 落位 `app/contexts/{compilation,execution,tools,observability,platform}`。

## 运行

```bash
uv sync
cp ../.env.example .env        # 或按需修改
.venv/bin/python -m app.main   # http://127.0.0.1:8010/health
```

## Spike / 测试

```bash
# 需要本地 docker compose（postgres + redis）已启动
.venv/bin/python spikes/spike_phase0.py      # LangGraph 核心原语端到端验证
.venv/bin/python spikes/spike_langfuse.py    # Langfuse CallbackHandler 接入（本地 mock OTLP）
.venv/bin/pytest -q                          # health + integration spike（无 postgres 时自动 skip）
```

## 目录

```
app/            # 阶段 0 骨架（config / shared / contexts / main.py）
spikes/         # 阶段 0 验证脚本（不进入 app 层）
tests/          # pytest（integration 标记需要本地 postgres）
```

依赖版本见 `pyproject.toml` / `uv.lock`；阶段 0 实测结果见 `../docs/spikes/01-阶段0选型验证报告.md`。
