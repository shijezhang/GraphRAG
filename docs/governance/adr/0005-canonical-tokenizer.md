# ADR-0005: 检索分词器的唯一实现

- 状态：Accepted
- 日期：2026-11-30
- 相关：T4 / E6

## 背景

`SparseRetriever` 使用 CJK 感知分词（汉字逐字、非汉字按空白和标点切分），但 `GraphGlobalRetriever` 的社区 BM25 预筛使用 `text.lower().split()`。中文文本没有空格，查询与社区摘要都只会得到一个整串 token，BM25 分数几乎恒为 0，预筛退化为按列表顺序截断，可能丢掉真正相关的社区。

## 决策

1. 新增 `src/retrieval/tokenization.py::tokenize`，作为 BM25 类检索的唯一分词实现。
2. `SparseRetriever` 与 `GraphGlobalRetriever` 都导入该函数：
   - chunk 索引与查询；
   - 社区摘要语料与查询。
3. 删除 `sparse.py` 中的私有 `_tokenize`，测试改为直接测试公共函数。
4. 增加回归测试：构造 61 个社区，让唯一匹配社区位于第 61 位；旧实现会在 top-60 预筛中丢掉它，新实现必须保留。

## 后果

- GLOBAL 预筛在中文语料上的召回行为发生有意变化（修复）。纯字母英文单词的匹配行为不变；含连字符/标点的英文 token 会被规范化（如 `value-based` → `valuebased`），BM25 的 term frequency 与排序可能变化，这是统一分词的有意结果。
- 若未来引入专业分词器（jieba 等），只需替换 `tokenize` 一处，两个检索器同时受益。
- `tokenize` 位于 retrieval 层，不依赖任何业务模块，可被同层或上层安全复用。
