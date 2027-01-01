"""模型工厂（infrastructure）：生产用 init_chat_model；测试/本地用确定性 FakeChatModel。"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from typing import Any

from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from app.contexts.compilation.domain.spec import ModelConfig
from app.shared.logging import log_warning


class FakeChatModel(BaseChatModel):
    """确定性假模型：支持 bind_tools（忽略工具）、流式 token、可选延迟（并发测试）。"""

    response_text: str = "ok"
    delay_seconds: float = 0.0

    @property
    def _llm_type(self) -> str:
        return "fake-llm"

    def bind_tools(self, tools: Any, **kwargs: Any) -> FakeChatModel:
        return self

    def _make_ai_message(self) -> AIMessage:
        text = self.response_text
        return AIMessage(
            content=text,
            usage_metadata={
                "input_tokens": 8,
                "output_tokens": max(1, len(text) // 2),
                "total_tokens": 8 + max(1, len(text) // 2),
            },
        )

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._make_ai_message())])

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        return ChatResult(generations=[ChatGeneration(message=self._make_ai_message())])

    def _chunks(self) -> list[AIMessageChunk]:
        text = self.response_text
        step = max(2, min(8, len(text) or 1))
        pieces = [text[i : i + step] for i in range(0, len(text), step)] or [""]
        chunks: list[AIMessageChunk] = []
        for idx, piece in enumerate(pieces):
            is_last = idx == len(pieces) - 1
            kwargs: dict[str, Any] = {"content": piece}
            if is_last:
                kwargs["usage_metadata"] = {
                    "input_tokens": 8,
                    "output_tokens": max(1, len(text) // 2),
                    "total_tokens": 8 + max(1, len(text) // 2),
                }
            chunks.append(AIMessageChunk(**kwargs))
        return chunks

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        for chunk in self._chunks():
            gen = ChatGenerationChunk(message=chunk)
            if run_manager:
                run_manager.on_llm_new_token(str(chunk.content), chunk=gen)
            yield gen

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        for chunk in self._chunks():
            gen = ChatGenerationChunk(message=chunk)
            if run_manager:
                await run_manager.on_llm_new_token(str(chunk.content), chunk=gen)
            yield gen


class FakeModelFactory:
    """测试/本地演示：按模型配置名生成确定性假模型；名称含 slow 时加延迟。"""

    def create(self, model_name: str, cfg: ModelConfig) -> FakeChatModel:
        delay = 0.25 if "slow" in cfg.name else 0.0
        text = f"[fake:{cfg.name}] 已收到请求并处理完成（model={model_name}）。"
        return FakeChatModel(response_text=text, delay_seconds=delay)


_OPENAI_COMPATIBLE_PROVIDERS = frozenset({
    "openai",
    "openrouter",
    "deepseek",
    "aliyun",
    "aliyun-maas",
    "openai_compatible",
    "openai-compatible",
})


def resolve_secret_ref(secret_ref: str) -> str | None:
    """解析 secret_ref（env:VAR_NAME / secret://env/VAR_NAME）为环境变量值；不记录密钥内容。"""
    ref = (secret_ref or "").strip()
    if not ref:
        return None
    env_name = ""
    if ref.startswith("env:"):
        env_name = ref[4:].strip()
    elif ref.startswith("secret://env/"):
        env_name = ref[len("secret://env/") :].strip()
    if not env_name:
        log_warning("model-factory", "unsupported secret_ref format", secret_ref_prefix=ref[:24])
        return None
    value = os.environ.get(env_name)
    if not value:
        log_warning("model-factory", "secret_ref env var missing", env_name=env_name)
        return None
    return value


class LangChainModelFactory:
    """生产：OpenAI 兼容端点（带 base_url）走 ChatOpenAI；其余走 init_chat_model(provider:model)。"""

    def create(self, model_name: str, cfg: ModelConfig) -> Any:
        try:
            provider = (cfg.provider or "openai").lower()
            base_url = (cfg.base_url or "").strip()
            api_key = resolve_secret_ref(cfg.secret_ref)
            if base_url or provider in _OPENAI_COMPATIBLE_PROVIDERS:
                from langchain_openai import ChatOpenAI

                kwargs: dict[str, Any] = {"model": cfg.name, "temperature": cfg.temperature}
                if cfg.max_tokens:
                    kwargs["max_tokens"] = cfg.max_tokens
                if base_url:
                    kwargs["base_url"] = base_url
                if api_key:
                    kwargs["api_key"] = api_key
                return ChatOpenAI(**kwargs)

            from langchain.chat_models import init_chat_model

            model_str = cfg.name if ":" in cfg.name else f"{provider}:{cfg.name}"
            kwargs = {"temperature": cfg.temperature}
            if cfg.max_tokens:
                kwargs["max_tokens"] = cfg.max_tokens
            return init_chat_model(model=model_str, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 模型初始化失败需显式降级提示
            log_warning("model-factory", "model factory init failed", model=cfg.name, error=type(exc).__name__)
            raise
