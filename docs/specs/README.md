# 规格与验收标准（docs/specs）

> 规则见 `.claude/rules/testing.md`。每个功能/缺陷修复一个文件：`<feature>.md`。

## 模板

```markdown
# <Feature> 规格

## 1. 背景与范围
- 目标 / 非目标

## 2. 领域归属（DDD）
- Bounded context：
- 聚合/值对象：
- 用例（命令/查询）：
- 端口/适配器：
- 领域事件：

## 3. API / SSE / Spec 影响
- 端点（方法 路径）：请求/响应要点、状态码、problem+json code、幂等/并发
- SSE 事件（如适用）：
- AgentSpec 字段变更（如适用）：

## 4. 验收标准（EARS）

| AC | 句式 | 验证方式 |
|---|---|---|
| AC-XXX-01 | WHEN ... THE SYSTEM SHALL ... | `tests/...::test_...__AC_XXX_01` |

## 5. 测试映射
| AC | 测试文件 / 用例 |
|---|---|
| AC-XXX-01 | ... |

## 6. 检查点
- 边界条件：
- 错误处理：
- 并发/多副本：
- 安全：
- 兼容性：
- 可观测性/性能预算：
```

## 约定

- AC 编号：`AC-<模块>-<序号>`（模块用大写短名，如 `PUBLISH`、`GRAPH`、`RUN`、`INTERRUPT`、`SPEC`、`EVAL`、`BUILD`、`SSE`、`API`）。
- 每条 AC 至少一个可执行测试引用该编号；测试名称用 `__AC_<MODULE>_<NN>` 或注释 `// AC-MODULE-NN`。
- 规格变更需同步更新 AC 与测试（删除 AC 需说明理由）。
