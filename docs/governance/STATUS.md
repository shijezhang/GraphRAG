# 架构治理状态

本文件是架构降熵工作的唯一进度来源。原则：Single Source of Truth、Canonical Implementation、Deep Modules、高内聚低耦合、Locality of Change、Deletion over Accumulation、Enforceable Architecture。

## 基线

| 项目 | 值 |
|---|---|
| 基线提交 | `ec25959` |
| 分支 | `worktree-arch-governance` |
| 测试 | 75 passed（`pytest tests/ -q`） |
| Lint | `ruff check .` 通过，`ruff format --check .` 通过 |
| Python | CI 覆盖 3.10 / 3.11；本地验证使用 3.12 venv |
| 数据产物 | `data/` 被 Git 忽略，需本地构建；worktree 中默认没有真实产物 |

## 架构地图

依赖方向自上而下，不允许反向依赖；组合根（`src/main.py`、`app.py`、`eval/run_eval.py`）可以依赖任意层。

```
组合根:      src/main.py (Typer CLI)   app.py (Gradio)   eval/run_eval.py
                │                        │                  │
Agent:      src.agent.agent  ── config, extraction, retrieval
                │
Retrieval:  src.retrieval.{hybrid, router, sparse, dense, graph_local, graph_global, fusion}
                │        └── config, document, extraction, graph, utils
Graph:      src.graph.{builder, community, summarizer}
                │        └── config, extraction, document, utils
Extraction: src.extraction.{llm_client, entity_extractor, prompts}
                │        └── config, document
Document:   src.document.{loader, chunker}
                │        └── config
Foundation: src.config   src.utils
```

- 依赖图无环（AST 扫描确认）。
- 跨层通信只通过 `Settings`、`LLMClientProtocol` 与磁盘产物契约。
- 离线索引与在线查询通过三个 JSON 产物解耦：`chunks.json`、`knowledge_graph.json`、`communities.json`。

## 架构熵清单

| ID | 问题 | 影响 | 处置 | 状态 |
|---|---|---|---|---|
| E1 | `Chunk.chunk_index` 在每个文档内从 0 重置，但 `fusion` 以它作为跨来源的 chunk 身份 | 多文档语料中不同 chunk 被错误合并，分数与来源归属错乱 | 统一为语料级顺序下标 | 已完成 |
| E2 | chunk JSON 结构在 `main.ingest`、`dense.save`、测试中重复手写 | 改字段需同步多处，易漂移 | `Chunk.to_dict/from_dict/save_to_json` | 已完成 |
| E3 | community JSON 结构在 `main._save_communities` 与 `graph_global.load_communities` 重复 | 同上 | `Community` 序列化 + 模块级 save/load | 已完成 |
| E4 | 产物路径字面量散落在 config、llm_client、main、hybrid、eval | 覆盖 `paths.*` 后部分组件仍读写默认路径 | 组合根注入 `settings.paths.*` | 已完成（含 pipeline 脚本） |
| E5 | 代码默认值与 `configs/default.yaml` 漂移（chunking 1000/200 vs 500/100）；`graph.resolution` 从未被读取；`llm_cache_dir` 未使用 | 配置不是唯一事实来源 | 对齐默认值、删除失效字段、增加漂移测试 | 已完成 |
| E6 | `sparse._tokenize` 与 `graph_global` 的 `.split()` 是两套分词；后者对中文整体成一个 token | GLOBAL 的 BM25 预筛在中文上近乎失效 | 提取共享 CJK tokenizer | 已完成 |
| E7 | 死代码：`ENTITY_MERGE_*`、`GraphBuilder._entity_registry`、空的 `src/evaluation/`、未使用的 `tiktoken` 依赖 | 误导后续开发与安装成本 | 删除（QueryRouter LLM 模式另议） | 已完成 |
| E8 | 没有可执行的依赖方向/无环约束 | 后续开发可重新引入跨层依赖或环 | AST 架构测试纳入 CI | 已完成 |
| E9 | `ExpertAgent.chat`/`chat_stream` 重复历史记账；`app.py` 用替换全局 history 的方式规避并发 | 行为一致性差，并发语义脆弱 | 提取统一记账路径；并发模型另议 | 已完成：记账归一 + 按会话 history |
| E10 | `DenseRetriever.save/load` 无调用方，README 却声称流水线产出 dense 索引 | 文档与实现不一致 | 待产品决策：接线或删除 | 已完成：build-dense / --with-dense / 启动加载 |
| E11 | `graph_global` 的 top_n=60、relevance>0.2 为硬编码 | 无法按语料调优 | 待决策是否提升为配置 | 已完成：prefilter_top_n / relevance_threshold |
| E12 | `main.ingest --output` 默认值为字面量路径，绕过 `settings.paths` | 覆盖路径配置时行为不一致 | 默认改为 `settings.paths.chunks_file` | 已完成 |
| E13 | 复审发现：eval GLOBAL 漏传缓存、AST 守卫可绕过、部分测试未验证目标行为、配置校验边缘 | 成本回归与“假绿”测试 | 注入缓存、增强导入解析/canary、spy 分辨率、补 NaN/inf/空社区校验 | 已完成 |
| E14 | LOCAL 最终 top-k 借用 `dense.top_k` | 调整 dense 参数会意外改变本地结果数 | 新增 `retrieval.fusion.top_k` | 已完成 |
| E15 | 复核发现：AST 守卫把包内 re-export 误判为自环；新顶层包/组合根 import 未覆盖 | 合法包结构被阻塞，守卫存在绕过面 | 过滤自环与隐式父包边、分层登记、禁止 src 导入 app/eval | 已完成 |
| E16 | 复审发现：Dense 只校验数量、D1/D2 测试假绿、LLM 路由异常未回退、负 level 绕过预筛、空 chunks 崩溃、dense 入口不可达 | 静默旧索引/查询崩溃/测试未覆盖真实接线 | 指纹+模型+维度校验、非默认值测试、路由回退、level clamp、空 chunks 防护、dense.enabled 接线 | 已完成 |

## 批次记录

每批必须：行为基线 → 迁移全部调用方 → 删除旧实现 → 测试/lint → 独立复审 → 提交。

| 批次 | 范围 | 验证 | 提交 |
|---|---|---|---|
| B0 | 治理基线、架构地图、任务池、CLAUDE.md | 文档审阅 | `2933abd` |
| B1 | chunk 身份归一 + 序列化唯一实现 | 78 passed；ruff clean | `6f0d2de` |
| B2 | community 序列化唯一实现 + 路径/缓存所有权收口 | 82 passed；ruff clean | `1bc9ab8` |
| B3 | 配置默认值对齐、分辨率配置化、ingest 使用 raw_data | 87 passed；ruff clean | `4cd288a` |
| B4 | 共享 CJK tokenizer，修复 GLOBAL 中文预筛 | 88 passed；ruff clean | `e195be5` |
| B5 | 删除死代码与无用依赖 | 88 passed；ruff clean | `2a06dbf` |
| B6 | AST 架构防回归测试（无环/分层/组合根隔离） | 91 passed；ruff clean | `9150572` |
| B7 | Agent 轮次记账归一 + 可注入检索器 | 98 passed；ruff clean | `770a681` |
| B8 | README/CLAUDE.md 同步 + 真实产物兼容性冒烟 | 98 passed；ruff clean；smoke OK | `d807e61` |
| B9 | 独立复审修复：eval 缓存、AST 守卫、测试有效性、配置校验 | 111 passed；ruff clean；smoke OK | `5a429be` |
| B10 | 融合 top-k 归属修正 + GraphLocal 行为基线 | 115 passed；ruff clean；smoke OK | `6da8e74` |
| B11 | 复核修复：AST 自环假阳性 + 守卫边界补强 | 119 passed；ruff clean；smoke OK | `ff66f5b` |
| B12 | pipeline 脚本去掉默认源/产物路径字面量 | `bash -n`、`--help`、dry run 通过；119 passed | `99352b6` |
| B13 | D1+D4：GLOBAL 预筛/阈值配置化 + 每层独立索引 | 123 passed；ruff clean | `838280e` |
| B14 | D2：LLM 路由模式配置接线 | 127 passed；ruff clean | `b117c90` |
| B15 | D3：Dense 索引持久化 + build-dense/--with-dense | 132 passed；ruff clean | `015d03f` |
| B16 | D5：Gradio 按会话隔离历史 + Agent 外部 history | 136 passed；ruff clean；smoke OK | `7615d0d` |
| B17 | 复审修复：Dense 完整性/测试假绿/路由回退/负 level/空 chunks/dense 接线 | 147 passed；ruff clean；smoke OK | `4d93984` |

## 验证证据

- `pytest tests/ -q`：147 passed（16 个测试模块）。
- `ruff check .` 与 `ruff format --check .`：通过。
- 真实产物冒烟（复制主仓库 `data/` 到 worktree，只读）：33 chunks 且索引连续唯一；图谱 701 节点 / 642 边；社区 3 层（134/141/145）；本地查询返回 10 个 chunk，来源包含 `bm25` 与 `graph_local`；GLOBAL level 1 预筛 60/141 个候选。
- CLI 冒烟：`info` 显示 500/100 分块配置；`ingest` 输出 schema 为 `content/metadata/chunk_index`，metadata 不再重复 `chunk_index`。
- 可编辑安装：`uv pip install -e . --no-deps` 后 `import src` 与 `python -m src.main --help` 正常。
