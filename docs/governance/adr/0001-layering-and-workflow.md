# ADR-0001: 架构分层与治理工作流

- 状态：Accepted
- 日期：2026-11-30
- 基线：`ec25959`

## 背景

代码库已具备离线索引、在线检索、CLI、Gradio 与评测五类入口，但缺少显式的依赖方向约束，且存在重复的序列化、路径与分词实现。目标是让后续大量并行 Agent 能在明确边界内修改代码，而不重新引入熵。

## 决策

1. 采用单向分层依赖：`config/utils → document → extraction → graph → retrieval → agent → composition roots`。下层不得导入上层；同层可以协作。
2. 组合根仅限 `src/main.py`、`app.py`、`eval/run_eval.py`，允许依赖任意层；业务模块不得导入组合根。
3. 跨模块契约固定为：
   - `Settings`（配置）与 `LLMClientProtocol`（LLM 能力）；
   - 磁盘产物 JSON：`chunks.json`、`knowledge_graph.json`、`communities.json`；
   - `RetrievalResult`（检索输出）。
4. 每批重构必须完整闭环：建立基线 → 迁移所有调用方 → 删除旧实现 → 测试/lint → 独立复审 → 提交；禁止新旧实现长期并存。
5. 架构约束用 AST 测试固化，随 `pytest` 在 CI 执行。

## 后果

- 新增跨层能力必须先判断归属层，必要时调整分层决策并记录新 ADR。
- 序列化、tokenizer、路径等公共语义将逐步收敛到唯一实现。
- 组合根可以因编排需要而较厚，但业务逻辑不得下沉到组合根。
