# deploy · 本地开发依赖栈（阶段 0）

```bash
docker compose -f deploy/docker-compose.yml up -d      # postgres(pgvector)
docker compose -f deploy/docker-compose.yml --profile storage up -d   # 追加 MinIO（可选）
docker compose -f deploy/docker-compose.yml ps
docker compose -f deploy/docker-compose.yml down
```

| 服务 | 镜像 | 宿主端口 | 说明 |
|---|---|---|---|
| PostgreSQL 16 + pgvector | `pgvector/pgvector:pg16` | **5433** | 库 `langgraph_agent`，用户/密码 `langgraph` / `langgraph_dev_password`；initdb 创建 `vector` 扩展与 `lg_checkpoints`/`lg_store` schema |
| MinIO（可选 profile `storage`） | `minio/minio` | 9002/9003 | artifact/技能包（阶段 3）；本机镜像拉取受限时可暂不启用 |

> 宿主端口避开本机已占用端口；应用默认端口：runtime 8010、server 8082、web 5174。

**Redis**：不单独起容器，复用现有 `iam-redis`（`REDIS_URL=redis://:iamredis123@127.0.0.1:6379/0`）；发布锁 key 形如 `langgraph-agent:server:publish-lock:{agent_id}`（前缀由 `REDIS_KEY_PREFIX` 配置）。

初始化说明：`initdb/01-init.sql` 创建 `vector` 扩展和 `lg_checkpoints`、`lg_store` schema。LangGraph saver/store 通过连接串 `options=-csearch_path=<schema>,public` 使用独立 schema（保留 public 以可见 vector 类型）；应用首次启动调用 `setup()` 幂等建表。
