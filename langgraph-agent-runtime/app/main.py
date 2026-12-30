"""langgraph-agent-runtime 入口（阶段 0 骨架：健康检查）。

阶段 1 起在 bootstrap 中装配 GraphCompiler / GraphRegistry / Thread-Run service，
并挂载 /internal/v1/* 路由。当前仅提供 /health 用于本地栈连通性验证。
"""

from __future__ import annotations

import uvicorn
from fastapi import FastAPI

from app.config import get_settings

app = FastAPI(title="langgraph-agent-runtime", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, object]:
    settings = get_settings()
    return {"status": "ok", "service": settings.app_name, "phase": 0}


def main() -> None:
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
