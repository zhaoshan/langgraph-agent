"""中间件工厂：把 spec.middleware / node.middleware 映射为 LangChain 1.x 内置 middleware。"""

from __future__ import annotations

from typing import Any, cast

from app.contexts.compilation.application.ports import ModelFactoryPort
from app.contexts.compilation.domain.spec import AgentSpec, MiddlewareDef, NodeDef
from app.shared.logging import log_warning


def _model(factory: ModelFactoryPort, spec: AgentSpec, name: str | None) -> Any:
    key = name or ("default" if "default" in spec.models else next(iter(spec.models), "default"))
    cfg = spec.models.get(key)
    if cfg is None and spec.models:
        cfg = next(iter(spec.models.values()))
    if cfg is None:
        from app.contexts.compilation.domain.spec import ModelConfig

        cfg = ModelConfig()
    return factory.create(key, cfg)


def build_middlewares(
    spec: AgentSpec, node: NodeDef, model_factory: ModelFactoryPort
) -> list[Any]:
    """解析 node.middleware 名称 → spec.middleware 配置（或默认）→ 构造 middleware 实例。"""
    try:
        from langchain.agents.middleware import (
            ContextEditingMiddleware,
            HumanInTheLoopMiddleware,
            ModelCallLimitMiddleware,
            ModelFallbackMiddleware,
            ModelRetryMiddleware,
            PIIMiddleware,
            SummarizationMiddleware,
            ToolCallLimitMiddleware,
            ToolErrorMiddleware,
            ToolRetryMiddleware,
        )
    except Exception as exc:  # noqa: BLE001 - 依赖不可用时降级（无 middleware）
        log_warning("middleware-factory", "langchain middleware import failed", error=type(exc).__name__)
        return []

    configs: list[MiddlewareDef] = []
    for name in node.middleware:
        matches = [m for m in spec.middleware if m.type == name or (m.model_dump().get("id") == name)]
        if matches:
            configs.extend(matches)
        else:
            configs.append(MiddlewareDef(type=name))

    result: list[Any] = []
    for cfg in configs:
        extra: dict[str, Any] = cfg.model_dump()
        try:
            if not cfg.enabled:
                continue
            if cfg.type == "summarization":
                kwargs: dict[str, Any] = {}
                trigger_tokens = extra.get("max_tokens_before_summary") or extra.get("trigger_tokens")
                if trigger_tokens:
                    kwargs["trigger"] = ("tokens", int(trigger_tokens))
                keep_messages = extra.get("messages_to_keep")
                if keep_messages:
                    kwargs["keep"] = ("messages", int(keep_messages))
                result.append(
                    SummarizationMiddleware(model=_model(model_factory, spec, cfg.model or node.model), **kwargs)
                )
            elif cfg.type == "tool_error":
                result.append(
                    ToolErrorMiddleware(on_error=lambda exc, req: f"tool error: {type(exc).__name__}")
                )
            elif cfg.type == "tool_retry":
                result.append(
                    ToolRetryMiddleware(
                        max_retries=int(extra.get("max_retries", 2)),
                        on_failure=cast(Any, str(extra.get("on_failure", "continue"))),
                    )
                )
            elif cfg.type == "model_retry":
                result.append(ModelRetryMiddleware(max_retries=int(extra.get("max_retries", 2))))
            elif cfg.type == "model_fallback":
                fallback_name = extra.get("fallback_model")
                if fallback_name:
                    result.append(ModelFallbackMiddleware(_model(model_factory, spec, fallback_name)))
            elif cfg.type == "model_call_limit":
                result.append(ModelCallLimitMiddleware(run_limit=int(extra.get("max_calls", 20))))
            elif cfg.type == "tool_call_limit":
                result.append(ToolCallLimitMiddleware(run_limit=int(extra.get("max_calls", 20))))
            elif cfg.type == "pii":
                pii_type = str(extra.get("pii_type", "email"))
                strategy = str(extra.get("mode") or extra.get("strategy") or "redact")
                result.append(PIIMiddleware(pii_type=pii_type, strategy=cast(Any, strategy)))
            elif cfg.type == "context_editing":
                result.append(ContextEditingMiddleware())
            elif cfg.type == "human_in_the_loop":
                interrupt_on = extra.get("interrupt_on") or {}
                if isinstance(interrupt_on, dict) and interrupt_on:
                    result.append(HumanInTheLoopMiddleware(interrupt_on=interrupt_on))
            # 其它内置 middleware（tool_selector/tool_search/...）在阶段 3+ 接入
        except Exception as exc:  # noqa: BLE001 - 单个 middleware 构造失败不阻断编译
            log_warning(
                "middleware-factory",
                "middleware construction failed; skipped",
                middleware=cfg.type,
                error=f"{type(exc).__name__}: {exc}",
            )
    return result
