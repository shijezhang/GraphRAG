# ADR-0011: Dense 索引持久化

- 状态：Accepted
- 日期：2026-11-30
- 相关：D3

## 背景

`DenseRetriever.save/load` 早已存在，但没有任何调用方；README 声称流水线产出 `dense.index`，实际每次启用 `use_dense=True` 都在进程内重新编码全部 chunk。embedding 是流水线中最耗时的步骤之一，重复启动时成本无法复用。

## 决策

1. 新增 `PathsConfig.dense_dir`（`processed_data / "dense"`），作为索引与对应 chunk 列表的唯一位置。
2. 新增 CLI `graphrag build-dense`：加载 `paths.chunks_file`，构建 FAISS 索引并保存到 `paths.dense_dir`；`build_pipeline.sh --with-dense` 可选调用。
3. `HybridRetriever.index_from_files(..., use_dense=True)`：
   - 若 `dense_dir/dense.index` 存在，调用 `DenseRetriever.load(dense_dir, expected_chunks=chunks)`；
   - 加载失败（缺失、损坏、模型/维度/指纹不匹配）时重建；
   - 否则使用持久化索引。
4. `DenseRetriever.save` 额外写入 `dense_meta.json`（model、dim、chunk_count、chunks fingerprint）；`load` 校验模型名、FAISS 维度、向量数、chunk 指纹，并可用 `expected_chunks` 拒绝“数量相同但内容/顺序不同”的陈旧索引。
5. `DenseRetrievalConfig.enabled`（默认 false）让 `ExpertAgent` 在 `initialize()` 时加载/构建 dense，并在每次检索时传入 `use_dense`；CLI/Gradio 因此能真正使用持久化索引。
6. `build-dense` 对空 chunks 明确报错；`DenseRetriever.index([])` 抛 `ValueError`，避免空索引导致 embedding 维度错误。
7. 测试：fake embedding 模型下验证 index/search/save/load 往返、空 chunks、模型不匹配、缺失 metadata、同数量不同内容、索引与 chunk 数不匹配；HybridRetriever 验证优先加载、缺失时构建、指纹不匹配时重建。

## 后果

- Dense 仍是默认关闭的可选路径；设置 `retrieval.dense.enabled=true` 后重复启动可跳过 embedding 编码。
- 同数量但内容/顺序变化的陈旧索引现在会因指纹不匹配而重建；模型或 embedding 维度变化也会被拒绝，避免查询期 FAISS 崩溃。
- `faiss`/`sentence_transformers` 仍然延迟 import；未启用 dense 的环境不加载重依赖。
