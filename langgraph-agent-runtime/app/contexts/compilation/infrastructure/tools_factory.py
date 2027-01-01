"""把 ToolDef 转换为 LangChain StructuredTool（通过 ToolRunnerPort 执行；阶段 3A 由 tools 执行器实现）。"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field, create_model

from app.contexts.compilation.application.ports import ToolRunnerPort
from app.contexts.compilation.domain.spec import ToolDef

_PY_TYPES: dict[str, Any] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


def json_schema_to_pydantic(name: str, schema: dict[str, Any] | None) -> type[BaseModel]:
    schema = schema or {}
    props: dict[str, Any] = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    fields: dict[str, Any] = {}
    for prop_name, prop in props.items():
        typ = _PY_TYPES.get(str((prop or {}).get("type", "string")), Any)
        default = (prop or {}).get("default")
        desc = (prop or {}).get("description", "")
        if prop_name in required:
            fields[prop_name] = (typ, Field(..., description=desc))
        else:
            fields[prop_name] = (typ | None, Field(default, description=desc))
    if not fields:
        return create_model(f"{name}_Input")
    return create_model(f"{name}_Input", **fields)


def build_langchain_tool(tool_def: ToolDef, runner: ToolRunnerPort) -> BaseTool:
    args_model = json_schema_to_pydantic(tool_def.name or tool_def.id, tool_def.input_schema)

    async def _run(**kwargs: Any) -> str:
        try:
            result = await runner.invoke(tool_def, kwargs, state={})
        except Exception as exc:  # noqa: BLE001 - 工具错误转为模型可读文本
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False)
        if isinstance(result, str):
            return result
        return json.dumps(result, ensure_ascii=False, default=str)

    return StructuredTool.from_function(
        coroutine=_run,
        name=tool_def.name or tool_def.id,
        description=tool_def.description or tool_def.name or tool_def.id,
        args_schema=args_model,
    )
