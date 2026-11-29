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
   - 若 `dense_dir/dense.index` 存在，先 `DenseRetriever.load`；
   - 加载失败（损坏/缺文件）或 `chunk_count` 与当前 chunks 数不一致时重建；
   - 否则使用持久化索引。
4. `DenseRetriever.load` 校验 FAISS `ntotal` 与 chunk 数一致；`dense_chunks.json` 必须与 `chunks.json` 同序全量，保证 `chunk_index` 与图谱 `source_chunks` 对齐。
5. 测试：fake embedding 模型下验证 index/search/save/load 往返、索引与 chunk 数不匹配时拒绝加载；HybridRetriever 验证优先加载、缺失时构建、chunk 数不一致时重建。

## 后果

- Dense 仍是默认关闭的可选路径；开启后重复启动可跳过 embedding 编码。
- 若 `chunks.json` 重建但 dense 索引未重建，长度相同而顺序变化的风险无法靠数量校验发现；必须保持同一次 ingest 产物，`build-dense` 应在 ingest 后运行。
- `faiss`/`sentence_transformers` 仍然延迟 import；未启用 dense 的环境不加载重依赖。
