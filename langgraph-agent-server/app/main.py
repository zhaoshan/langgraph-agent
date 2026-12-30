"""langgraph-agent-server 入口（阶段 0 骨架：健康检查）。"""

from __future__ import annotations

import uvicorn
from fastapi import FastAPI

from app.config import get_settings

app = FastAPI(title="langgraph-agent-server", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, object]:
    settings = get_settings()
    return {"status": "ok", "service": settings.app_name, "phase": 0}


def main() -> None:
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
