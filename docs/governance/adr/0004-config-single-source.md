# ADR-0004: 配置的单一事实来源

- 状态：Accepted
- 日期：2026-11-30
- 相关：T3 / E5

## 背景

`configs/default.yaml` 是运行配置，但 `config.py` 中的默认值与 YAML 存在漂移（`chunking` 1000/200 vs 500/100）。`graph.resolution` 字段从未被任何代码读取：社区发现实际使用硬编码的 `[0.5, 1.0, 2.0, 4.0]`。这会让维护者误以为修改 YAML 能改变行为。

## 决策

1. `configs/default.yaml` 是运维默认值的权威来源；Pydantic 模型默认值必须与之保持一致。
2. 新增 `tests/unit/test_config.py::TestDefaultDrift`，逐字段比较 YAML 加载结果与代码默认值（排除密钥），任何漂移都会使 CI 失败。
3. 删除 `graph.resolution`，新增 `graph.resolutions: list[float]`：
   - 每个值产生一层社区划分；
   - `graph.max_community_levels` 仍作为成本上限，截取前 N 个分辨率；
   - 非空且全为正数由 `field_validator` 保证；
   - `CommunityDetector` 构造时接收该列表，默认值来自 `DEFAULT_GRAPH_RESOLUTIONS` 常量，避免第四份列表。
4. `graphrag ingest` 的 `source` 参数变为可选，缺省使用 `settings.paths.raw_data`，使 `raw_data` 配置真正生效。
5. `Settings.from_yaml` 在配置文件不存在时抛 `FileNotFoundError`，不再静默回落到代码默认值；显式配置路径拼错会立即暴露。
6. `graph.resolutions` 必须是有限正数，`graph.max_community_levels` 必须 ≥ 1；`configs/default.yaml` 的未知 key 由测试 `test_yaml_has_no_unknown_keys` 守护（运行时仍按 Pydantic `extra="ignore"` 兼容旧配置）。

## 后果

- 修改 YAML 中的分块、分辨率等默认值会直接改变运行时行为，并受漂移测试保护。
- 旧配置中的 `graph.resolution` 会被 Pydantic 忽略（`extra` 默认值）而不会报错，但仓库自带 YAML 若重新加入该 key，测试会失败并提示。
- `paths.raw_data`、`paths.eval_data`、`paths.llm_cache_dir` 均已有真实调用方。
- 缺失配置文件从“静默使用默认值”变为启动失败；这是有意的 fail-fast 行为。
