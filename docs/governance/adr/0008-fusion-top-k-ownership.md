# ADR-0008: 融合结果的 top-k 归属 FusionConfig

- 状态：Accepted
- 日期：2026-11-30
- 相关：T11

## 背景

`HybridRetriever._search_local` 融合多路检索结果后，使用 `retrieval.dense.top_k` 作为最终截断数量。默认配置下 `dense.top_k=10`，与预期一致，因此问题被掩盖；但该参数语义属于 Dense 检索源，而最终融合结果大小是 Fusion 的职责。调整 `dense.top_k` 会意外改变本地查询返回的 chunk 数，即使 Dense 未启用。

## 决策

1. `FusionConfig` 新增 `top_k: int = 10`，作为 LOCAL 查询融合后返回的 chunk 数。
2. `HybridRetriever` 使用 `settings.retrieval.fusion.top_k` 截断；`retrieval.dense.top_k` 只控制 Dense 检索源自身返回的候选数。
3. `configs/default.yaml` 显式写出 `retrieval.fusion.top_k: 10`，漂移测试保证代码默认值一致。
4. 新增 `tests/unit/test_hybrid.py`：dense.top_k=1、fusion.top_k=2 时，本地结果必须是 2，证明截断来源正确。

## 后果

- 默认行为不变（10 → 10）。
- 若用户曾用 `dense.top_k` 控制本地最终结果数，现在需要改用 `fusion.top_k`；这是语义修正，记录在配置表中。
- 融合策略与结果规模集中在 `FusionConfig`，与 RRF 常数同处一处。
