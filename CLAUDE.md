# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 常用命令

环境要求 Python ≥ 3.10（CI 覆盖 3.10 / 3.11）。

```bash
pip install -r requirements-dev.txt   # 运行时依赖 + pytest/ruff
pip install -e .                     # 安装 `graphrag` CLI entry point
cp .env.example .env                 # 填入 DEEPSEEK_API_KEY
```

```bash
ruff check .                # lint（CI 强制，line-length=120）
ruff format --check .       # 格式检查（CI 强制）
ruff format .               # 自动格式化

pytest tests/ -v
pytest tests/unit/test_fusion.py -v                                                    # 单文件
pytest tests/unit/test_fusion.py::TestRRFFusion::test_rrf_rewards_agreement_across_sources -v  # 单测试
```

```bash
bash scripts/build_pipeline.sh                 # ingest → build-graph → build-communities
bash scripts/build_pipeline.sh --skip-ingest   # 复用已有 chunks，从图谱开始
python3 -m src.main ingest data/raw/           # 分步执行（Typer CLI）
python3 -m src.main build-graph
python3 -m src.main build-communities
python3 -m src.main build-dense
python3 -m src.main info

graphrag chat                                  # 交互式 CLI（pip install -e . 后）
python app.py                                  # Gradio UI，http://localhost:7860
python eval/run_eval.py                        # 评测，需已有 data/ 产物和 API key
```

所有命令须在仓库根目录执行：默认配置路径 `configs/default.yaml` 和 `data/*` 产物路径都相对 CWD 解析。

注意：任何调用 `get_settings()` 的命令（包括不调用 LLM 的 `ingest`、`info`）在 `DEEPSEEK_API_KEY` 缺失时会立即报错，因为 `Settings` 的 validator 会急切校验 key。测试通过 `Settings.from_yaml(..., validate=False)` 绕开此限制。

## 架构总览

系统由磁盘产物解耦为两个阶段，四条入口共用 `src/` 的同一套模块：

```
离线索引: 文档 → RecursiveChunker → EntityRelationExtractor(LLM) → GraphBuilder → Leiden 社区 + LLM 摘要
          产物: data/processed/chunks.json, data/graphs/knowledge_graph.json, data/graphs/communities.json

在线查询: 问题 → QueryRouter ─ LOCAL  → BM25 + GraphLocal (+可选Dense) → fuse(RRF) → top-k → ExpertAgent → LLM
                              └ GLOBAL → 社区 BM25 预筛 → Map(LLM并发) → Reduce(LLM) → 完整答案
```

入口：`src/main.py`（Typer CLI）、`app.py`（Gradio，模块级单例 `ExpertAgent`）、`eval/run_eval.py`（三路检索对比评测）、`scripts/build_pipeline.sh`（索引编排）。索引产物位于 `data/`，已被 `.gitignore` 排除，需要本地构建。

### 离线索引

- `ingest` 支持 `.txt` / `.md` / `.markdown` / `.pdf`（PDF 按页拆成独立 `Document`）。分块 token 数由 `document/chunker.py::_estimate_tokens` 启发式估算（中文 1.5 字符/token、其他 4 字符/token），不依赖 tokenizer 库。CJK 无空格文本的重叠区按字符回溯，勿改回 `text.split()`。
- `build-graph` 对每个 chunk 并发调用 LLM 抽取实体/关系；单个 chunk 失败只跳过并记日志，不中断批次。`GraphBuilder` 用 `SequenceMatcher` 字符串相似度（阈值 0.85 硬编码）做实体去重：节点 key 为 `entity.name.lower().strip()`，引用不存在实体的关系会创建 `type="OTHER"` 占位节点。
- `build-communities` 按 `graph.resolutions` 中的每个分辨率分别独立运行 Leiden（或 Louvain），`graph.max_community_levels` 截取前 N 层，**每个 level 是独立划分，并非逐层细分的嵌套层级**。摘要失败会降级为占位摘要，不阻断流程。

### 在线查询

- `HybridRetriever` 是统一入口。路由默认使用启发式模式；`retrieval.router.use_llm=true` 时 `QueryRouter` 改为 LLM 二分类（每查询多一次调用，使用带缓存的客户端），LLM 调用失败会回退到启发式。关键词、阈值、惩罚系数在 `RouterConfig` 中配置。
- LOCAL 路径并发执行 BM25 与 graph_local（`ThreadPoolExecutor(max_workers=2)`），可选加入 dense，然后 `fuse()` 融合。默认 RRF（`k=60`），因为 BM25 分数量级（几十）与图检索（0–1）不可直接比较；`max_score` 仅作备选。最终截断使用 `retrieval.fusion.top_k`，`retrieval.dense.top_k` 只控制 Dense 源自身的候选数。
- GLOBAL 路径对 `retrieval.graph_global.community_level` 指定的社区层构建 BM25 索引，按 `prefilter_top_n`（默认 60）预筛，Map 阶段并发让 LLM 评估相关性并抽取要点，保留 relevance > `relevance_threshold`（默认 0.2）后取 `top_k`，最后 Reduce 一次生成完整答案。每个社区层各有自己的 BM25 索引，`search(..., community_level=N)` 会使用第 N 层的索引。它**返回最终答案字符串而不是 chunks**。社区预筛与 BM25 检索共用 `retrieval/tokenization.py::tokenize`，中文查询勿改回 `.split()`。
- `ExpertAgent` 对 GLOBAL 结果直接使用 `global_answer`，对 LOCAL 取前 5 个片段（每个截断 500 字符）拼入 Prompt。回答末尾的 `📎 检索方式: ... | 类型: ...` 来源标注是 `app.py` 解析 UI 元数据的隐式契约，修改格式需同步改 `app.py`。
- `app.py` 用 `gr.State` 按浏览器会话保存 `list[Message]`，并传给 `agent.chat_stream(..., history=...)`；`ExpertAgent.history` 只服务 CLI。并发用户之间不共享对话记忆，不要改回替换全局 history 的写法。

## 跨模块不变量与约定

- **产物必须同批次构建**：图节点/边上的 `source_chunks` 是 chunks 列表的整数下标，`graph_local` 用它回取文本；社区 `node_keys` 引用图节点 key。`chunks.json`、`knowledge_graph.json`、`communities.json` 必须来自同一次 ingest 流水线，否则检索结果错位。
- **`communities.json` 形状为 `list[level][community]`**；每个 community 含 `id/level/node_keys/title/summary/key_findings/importance_score`。`graph_global` 在 level 越界时回退到 0。
- **LLM 调用统一走 `LLMClientProtocol`**（`@runtime_checkable` Protocol + `create_llm_client()` 工厂）。新增依赖 LLM 的组件时接受 `llm: LLMClientProtocol | None = None` 参数并在测试中注入 `tests/helpers.py::MockLLMClient`，不要 monkeypatch OpenAI SDK。
- `batch_chat` / `batch_chat_json` 按 `llm.concurrency` 并发，**失败项在结果列表对应位置返回 `None` 而不抛异常**，调用方必须处理。`chat_json` 对截断/带 Markdown 围栏的 LLM 输出有恢复逻辑（`_parse_json_response`）。
- LLM 缓存是 opt-in：`create_llm_client` 默认无缓存；索引/eval 组合根显式传 `settings.paths.llm_cache_dir`，`ExpertAgent` 显式 `cache_dir=None`。缓存 key 为 `SHA-256(model|system|user)`，`chat_stream` 不缓存也不重试。
- **Dense 检索默认关闭，索引可持久化**：`graphrag build-dense` 通过 `DenseRetriever.index/save` 写入 `paths.dense_dir`（默认 `data/processed/dense/`），同时保存 `dense_meta.json`（模型、维度、chunk 指纹）。设置 `retrieval.dense.enabled=true` 后，`ExpertAgent.initialize()` 会加载/构建 dense，并在每次 `search` 传入 `use_dense`；`index_from_files(..., use_dense=True)` 优先 `load(dense_dir, expected_chunks=chunks)`，模型/维度/指纹不匹配时重建。`dense_chunks.json` 必须与 `chunks.json` 同序全量。`faiss` / `sentence_transformers` 均为函数内延迟 import。
- 配置链路为 YAML → `Settings.from_yaml()` → `get_settings()`。`${ENV_VAR}` 仅在字符串值整体为占位符时替换（不支持行内插值），`.env` 在 `src.config` import 时由 `dotenv` 加载。代码内默认值必须与 `configs/default.yaml` 一致，`tests/unit/test_config.py::TestDefaultDrift` 会逐字段校验；配置文件缺失会抛 `FileNotFoundError`，仓库 YAML 的未知 key 由 `test_yaml_has_no_unknown_keys` 守护。
- 产物路径统一走 `settings.paths.*`；`ingest` 的 `source`/`output` 缺省也解析自 `paths.raw_data`/`paths.chunks_file`。LLM 缓存路径由组合根显式传入 `paths.llm_cache_dir`。

## 测试

- 全部为离线单元测试（16 个模块、147 个用例），`tests/integration/` 目前只有 `__init__.py`。测试不发起网络请求，也不构建真实索引。
- `tests/unit/test_architecture.py` 用 AST 校验模块无环、分层方向、顶层包登记与组合根隔离；合法的包内 re-export 不会误报；新增跨层 import 会使 CI 失败（见 ADR-0001/ADR-0006）。
- pytest 配置在 `pyproject.toml`：`testpaths=["tests"]`、`asyncio_mode="auto"`、`tests/*` 豁免 `SIM117`。
- 测试依赖通过构造函数注入：`MockLLMClient` 从预置的 `responses` / `json_responses` 队列按调用顺序返回；`ExpertAgent` 可注入 `retriever`；构造 `Settings` 时用 `validate=False` 以跳过 API key 校验。

## 评测

`eval/run_eval.py` 直接实例化 BM25、GraphLocal、GraphGlobal 三路检索器（不经过 `HybridRetriever` / Agent），使用 `settings.paths.eval_data / "questions.json"` 的 10 道标注题，指标为 Keyword Coverage 与 LLM-as-Judge，结果写到 `settings.paths.eval_data / "results/detailed.json"`（默认 `eval/`）。产物路径与 LLM 缓存来自 `settings.paths.*`，`top_k=5` 仍为脚本内硬编码，且需要真实 API key。`src/evaluation/` 已删除，评测入口只在顶层 `eval/`。

## 已知边界

- 不支持增量更新：每次索引需重建产物；实体去重仅基于字符串相似度，语义别名无法合并。
- GLOBAL 路径的 BM25 预筛（top-60）和相关性阈值（0.2）为经验值，可能漏召回。
- 待决策项：目前无；原 D1–D5 已全部落地（GLOBAL 参数/层级、LLM 路由、Dense 持久化、按会话历史）。后续扩展见 `docs/governance/TASKS.md`。
- 更详细的设计取舍与 P0/P1/P2 演进记录见 `docs/technical-report.md`（本地未跟踪文件）。
