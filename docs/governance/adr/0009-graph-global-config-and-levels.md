# ADR-0009: GLOBAL 预筛参数配置化与按层索引

- 状态：Accepted
- 日期：2026-11-30
- 相关：D1 / D4

## 背景

`GraphGlobalRetriever` 的 BM25 预筛候选数（60）和 Map 相关性阈值（0.2）是硬编码经验值，无法按语料调优。同时，预筛索引只在初始化时按 `config.community_level` 构建一次；`search(query, community_level=N)` 若请求另一层，会拿第 N 层的社区列表去匹配另一层的分数，层级与索引错位。

## 决策

1. `GraphGlobalConfig` 新增：
   - `prefilter_top_n: int = 60`（≥1）；
   - `relevance_threshold: float = 0.2`（[0,1]）。
   `search` 与 `_prefilter_communities` 使用配置值，默认行为不变。
2. 为每个社区层分别构建 BM25 索引（`dict[int, BM25Okapi | None]`）；`search(..., community_level=N)` 与 `_prefilter_communities(..., level=N)` 使用第 N 层的索引和社区列表。
3. `configs/default.yaml` 显式写出两个新参数，漂移测试保证代码默认值一致。
4. 测试使用非默认值验证接线：`prefilter_top_n=2` 的截断、`relevance_threshold=0.5` 时 0.4 相关性被丢弃、`search(..., community_level=1)` 的 Map prompt 来自第 1 层；负层级在 `search` / `_prefilter_communities` 中 clamp 到 0。

## 后果

- 默认 60/0.2 行为不变；调参不需要改代码。
- 每层多一个 BM25 索引，内存随层数线性增加；社区总规模通常远小于 chunk 数，可接受。
- 空社区层索引为 `None`，预筛直接返回原列表；`search` 的空层/空层级保护保持不变。
