# 系统支持模型目录（Platform Model Catalog）

> 目的：基础信息中的模型选择必须来自系统管理维护的「支持的模型目录」，而不是让用户在 Agent Spec/模板中随意填写 provider/model。
> Bounded context：`langgraph-agent-server/app/contexts/platform`（domain/application/infrastructure/presentation）；表 `platform_models`（含 `base_url`/`secret_ref`/`kind`/`dimensions`，密钥只以环境变量/密钥引用形式存在；`kind=chat` 用于对话模型，`kind=embedding` 用于知识库 embedding，如 `openrouter:nvidia/nemotron-3.5-embed-1b` 2048 维）。
> API：`GET/POST/PUT/DELETE /api/v1/platform/models`；读取权限 `agent:read`，维护权限 `settings:write`。

## 验收标准（EARS）

| AC | 描述 | 测试映射 |
|---|---|---|
| AC-MODEL-01 | WHEN 客户端请求 `GET /api/v1/platform/models`，THE SYSTEM SHALL 返回系统目录中已启用的模型列表（`id/provider/name/label/default_temperature/default_max_tokens/enabled`），首次启动目录为空时写入内置种子：三个 DeepSeek chat 配置（openrouter:deepseek-v4.1-flash-1017 / aliyun-maas:deepseek-v4.1-flash / deepseek:deepseek-flash）+ 一个 OpenRouter embedding 配置（openrouter:nvidia/nemotron-3.5-embed-1b，2048 维）；目录非空时不覆盖/不补齐，尊重管理员维护与删除 | `server/tests/test_platform_models.py::test_list_supported_models_default_seed__AC_MODEL_01` |
| AC-MODEL-02 | WHEN 管理员调用 `POST/PUT/DELETE /api/v1/platform/models`，THE SYSTEM SHALL 维护模型目录；IF 模型重复 THEN 返回 409 `MODEL_ALREADY_EXISTS`；IF 不存在 THEN 返回 404 `MODEL_NOT_FOUND`；IF 字段非法 THEN 返回 422 | `test_model_catalog_crud_and_errors__AC_MODEL_02` |
| AC-MODEL-03 | WHEN 请求 `GET /api/v1/platform/models?include_disabled=true`，THE SYSTEM SHALL 返回包含已禁用模型；默认不返回禁用模型 | `test_list_supported_models_default_seed__AC_MODEL_01` |
| AC-MODEL-04 | WHEN 用户在构建工作台「基础信息 → 模型」配置模型，THE SYSTEM SHALL 仅允许从系统支持模型目录下拉选择并带入 provider/name/base_url/secret_ref/default_temperature/default_max_tokens（不再提供手动添加模型键表单）；不在目录时明确提示；图编排节点模型可直接选择系统模型并自动创建/复用 `spec.models` 键 | `web/src/features/build/modules/BasicsModule.test.tsx`、`web/src/features/build/BuildPage.test.tsx` |
| AC-MODEL-05 | WHEN AgentSpec 模型配置含 `base_url` 与 `secret_ref`（`env:VAR`/`secret://...`），THE SYSTEM SHALL 由 runtime 模型工厂解析环境变量密钥并通过 OpenAI 兼容 `ChatOpenAI` 初始化（不落库/不回传明文密钥） | `runtime/tests/test_model_factory.py::test_openai_compatible_base_url_and_secret_ref__AC_MODEL_05` |

| AC-MODEL-06 | WHEN 请求 `GET /api/v1/platform/models?kind=embedding` 或 `?kind=all`，THE SYSTEM SHALL 分别返回 embedding 模型（含 `kind=embedding`/`dimensions`）或全部模型；默认 `kind=chat` 不混入 embedding；embedding 模型缺失 dimensions 返回 422；runtime/server embedding provider 优先读取 `platform_models(kind=embedding)`，失败回退 env 配置 | `server/tests/test_platform_models.py::test_embedding_model_catalog__AC_MODEL_06` |
