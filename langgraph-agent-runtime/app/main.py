"""langgraph-agent-runtime 入口（阶段 1：编译器 + Runtime MVP）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, Request

from app.api.problem import register_exception_handlers
from app.api.router import api_router
from app.bootstrap import shutdown, startup
from app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await startup(app)
    try:
        yield
    finally:
        await shutdown(app)


app = FastAPI(title="langgraph-agent-runtime", version="0.2.0", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(api_router)


@app.get("/health")
async def health(request: Request) -> dict[str, Any]:
    settings = get_settings()
    container = getattr(request.app.state, "container", None)
    instances = len(container.registry.list_instances()) if container is not None else 0
    return {"status": "ok", "service": settings.app_name, "phase": 1, "loaded_instances": instances}


def main() -> None:
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    main()
