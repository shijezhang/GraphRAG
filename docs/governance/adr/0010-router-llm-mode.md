# ADR-0010: LLM 路由模式接线

- 状态：Accepted
- 日期：2026-11-30
- 相关：D2

## 背景

`QueryRouter` 支持启发式与 LLM 两种分类方式，但 `HybridRetriever` 构造时写死 `use_llm=False`，且没有任何配置入口。LLM 分支与提示词成为不可达代码，无法通过配置启用，也无法获得测试覆盖。

## 决策

1. `RouterConfig` 新增 `use_llm: bool = False`；默认仍为启发式，行为不变。
2. `HybridRetriever` 将 `settings.retrieval.router.use_llm` 传入 `QueryRouter`；启用时使用带 `paths.llm_cache_dir` 的客户端（路由分类可缓存）。
3. `QueryRouter` 增加可选 `llm` 注入参数；`use_llm=True` 且既无 `llm` 也无 `llm_config` 时抛 `ValueError`，避免静默退回启发式。
4. `configs/default.yaml` 写出 `use_llm: false`，漂移测试保护。
5. `_route_llm` 调用失败时记录 warning 并回退到启发式，避免单次路由失败让整个查询失败。
6. 测试覆盖 LLM 模式的 GLOBAL/LOCAL 分类、LLM 失败回退、缺少客户端时的错误，以及 `HybridRetriever` 按配置启用并注入带缓存的客户端。

## 后果

- 默认路由零额外成本；开启 LLM 路由后每个查询增加一次 LLM 往返，可由缓存缓解；LLM 不可用时自动退回关键词启发式。
- 两种模式共享 `RoutingResult`/`QueryType` 契约，检索路径无需区分来源。
- 启发式模式的既有行为与测试保持不变。
