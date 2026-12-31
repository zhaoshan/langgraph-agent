# API 错误码登记（新增 code 必须登记）

> 规范见 `.claude/rules/api-contracts.md` §4。错误统一 `application/problem+json`，客户端按 `code` 分支。

| code | HTTP | 说明 | 所属 context |
|---|---|---|---|
| `INVALID_MODEL` | 422 | 系统支持模型条目字段非法（id/provider/name/温度/token 上限等） | server/platform |
| `MODEL_NOT_FOUND` | 404 | 系统支持模型不存在 | server/platform |
| `MODEL_ALREADY_EXISTS` | 409 | 系统支持模型 id 已存在 | server/platform |
