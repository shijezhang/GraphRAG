# ADR-0002: Chunk 身份与序列化的唯一实现

- 状态：Accepted
- 日期：2026-11-30
- 相关：T1 / E1 / E2

## 背景

`Chunk.chunk_index` 原先在每个文档内从 0 重置，而 `fusion` 以 `chunk_index` 作为跨检索来源的 chunk 身份。多文档语料中 `(doc1, 0)` 与 `(doc2, 0)` 会被当成同一个 chunk 合并，导致分数累加错误、来源归属错误。图检索的 `source_chunks` 则使用 chunks 列表的全局位置，两套语义并存。

同时，chunk JSON 的序列化在 `main.ingest`、`DenseRetriever.save` 和测试中各自手写，字段变更需要同步多处。

## 决策

1. `chunk_index` 的唯一语义是 **chunk 在语料 chunks 列表中的全局位置**，等价于 `graph.source_chunks` 所使用的下标。
2. `RecursiveChunker.chunk_documents` 在汇总所有文档后统一重编号；`metadata` 不再重复存储 `chunk_index`。
3. `Chunk.load_from_json` 以文件顺序重新编号，忽略旧产物中的 `chunk_index`，使历史产物在读取时自动归一。
4. `Chunk.to_dict/from_dict/save_to_json/load_from_json` 是 chunk JSON 的唯一读写实现；`main.ingest` 与 `DenseRetriever` 必须使用它。
5. 增加回归测试：多文档索引全局唯一；旧产物重复下标在加载后归一；fusion 不合并不同文档的 chunk。

## 后果

- 现有 `chunks.json`、图谱与社区产物无需重建即可正确读取；`source_chunks` 仍指向列表位置。
- 如果未来需要“文档内块序号”，应新增独立字段，不能复用 `chunk_index`。
- 任何绕过 `Chunk.load_from_json` 自行解析 chunk JSON 的代码都被视为架构偏离。
