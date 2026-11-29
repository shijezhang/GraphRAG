# ADR-0003: 产物路径、序列化与 LLM 缓存的所有权

- 状态：Accepted
- 日期：2026-11-30
- 相关：T2 / T8 / E3 / E4

## 背景

产物路径在 `config.py`、`main.py`、`hybrid.py`、`llm_client.py` 与 `eval/run_eval.py` 中各自重复为字面量；community JSON 的读写分别在 CLI 与检索器中手写；`LLMClient` 默认把缓存写到 `data/processed/.llm_cache`，即使调用方覆盖了 `paths.processed_data` 也无法改变。

## 决策

1. **路径所有权**：`PathsConfig` 是 Python 代码中产物路径的唯一来源。业务模块不写入任何 `data/*` 字面量；组合根或已经持有 `Settings` 的组件通过 `settings.paths.*` 解析路径。
   - `HybridRetriever.index_from_files` 的参数默认值改为 `None`，内部回落到 `settings.paths.*`。
   - `ExpertAgent.initialize` 不再自行解析路径，直接透传。
   - `eval/run_eval.py` 使用 `settings.paths.chunks_file/graph_file/communities_file/eval_data/llm_cache_dir`。
2. **LLM 缓存所有权**：`LLMClient` / `create_llm_client` 默认关闭缓存，不再内置项目路径。需要缓存的组合根显式传入 `settings.paths.llm_cache_dir`：
   - `main.build_graph`、`main.build_communities`（索引构建）；
   - `HybridRetriever` 构造 `GraphGlobalRetriever` 时；
   - `eval.run_eval`。
   `ExpertAgent` 继续显式 `cache_dir=None`，避免缓存用户问答。
3. **Community 序列化**：`Community.to_dict/from_dict` 与模块级 `save_community_hierarchy/load_community_hierarchy` 是唯一实现；`main` 与 `GraphGlobalRetriever.load_communities` 必须使用它。
4. 增加测试：community 往返与默认值；LLM 缓存默认关闭。

## 后果

- 覆盖 `paths.*` 后，Python 侧的索引读取/写入与缓存位置保持一致。
- 库对象不再隐式创建文件；缓存策略由组合根决定，便于测试与多进程部署。
- `scripts/build_pipeline.sh` 默认不再硬编码源目录或产物路径：未传 `--source` 时由 `ingest` 解析 `paths.raw_data`，结束时只提示配置键名；`--source` 显式覆盖仍然可用。
