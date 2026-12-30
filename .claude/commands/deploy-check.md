---
description: 部署前检查（依赖、环境变量、数据库迁移、重启服务、契约兼容、可观测）
allowed-tools: Bash, Read
---
基于 `git diff --stat HEAD~N..HEAD`（或当前未提交变更）做部署前检查：

1. 依赖：Python 子应用是否 `pyproject.toml`/`uv.lock` 变化需 `uv sync`；web 是否需 `npm install && npm run build`。
2. 环境变量：新增/变更的 `Settings` 字段与 `.env.example` 是否同步，列出目标机器需要配置的变量（不输出真实密钥值）。
3. 数据/存储：是否有新表/新列（Alembic 或幂等 `ensure_schema`）、bucket/索引/种子脚本、checkpointer/store 配置变更。
4. 运行时：哪些服务需重启（server/runtime/web），重启顺序与验证命令；`/internal/v1/health`、runtime 实例加载/健康检查。
5. 外部依赖/网络：新增第三方域名、端口、SSO/CORS/代理/SSE 反向代理配置（SPA fallback、`X-Accel-Buffering: off`、`proxy_buffering off`）。
6. 兼容性：API/SSE/AgentSpec schema 是否向后兼容，是否需要发布新版本/迁移/Deprecation 说明。
7. 可观测性：对照 `.claude/rules/observability-release.md` 发布前检查清单逐项确认（或记录延期项）。
输出：可执行的部署 checklist 与验收命令。
