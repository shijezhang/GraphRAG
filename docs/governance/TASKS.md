# 优化任务池

规则：

- 只有具备明确输入、输出、验收标准且能独立验证的任务才进入执行。
- 每批任务必须完成全部调用方迁移，并删除被替代的实现。
- 需要产品决策或破坏性迁移的任务标记为 `待确认`，不阻塞其他任务。
- 完成后在 `STATUS.md` 的批次记录中登记。

## 执行中 / 待办

| ID | 任务 | 优先级 | 验收标准 | 状态 |
|---|---|---|---|---|
| T1 | 统一 chunk 身份与序列化 | P0 | 多文档 chunk_index 全局唯一；JSON 读写只有一个实现；新增回归测试 | 已完成 |
| T2 | 统一 community 序列化与产物路径 | P0 | save/load 只有一个实现；所有组件使用 `settings.paths.*`；测试覆盖往返 | 已完成 |
| T3 | 配置单一事实来源 | P0 | 代码默认值与 YAML 对齐；删除无人读取的字段；漂移测试守护 | 已完成 |
| T4 | 共享 CJK tokenizer | P0 | BM25 与 GLOBAL 预筛使用同一 tokenizer；中文预筛有测试 | 已完成 |
| T5 | 删除死代码与无用依赖 | P1 | 删除项无引用；测试/lint 通过；文档同步 | 已完成 |
| T6 | 架构防回归测试 | P1 | AST 测试校验无环与分层；CI 自动执行 | 已完成 |
| T7 | Agent 记账路径归一 | P2 | `chat`/`chat_stream` 共用历史与元数据记账；新增单元测试 | 已完成 |
| T8 | 评测脚本去硬编码 | P1 | `eval/run_eval.py` 使用 `settings.paths.*`；默认行为不变 | 已完成 |
| T9 | shell 脚本路径提示与配置读取 | P3 | `build_pipeline.sh` 不重复硬编码产物路径/默认源 | 已完成 |
| T10 | 独立复审发现修复 | P0 | eval 缓存注入、AST 守卫健壮性、测试有效性、配置校验 | 已完成 |
| T11 | 融合 top-k 归属修正 | P1 | `retrieval.fusion.top_k`；默认行为不变；回归测试 | 已完成 |
| T12 | GraphLocal 行为基线 | P2 | 节点/边/邻居 chunk 收集、JSON 字符串兼容、无匹配 | 已完成 |
| T13 | AST 守卫边界补强 | P1 | 自环/包 re-export 不误报；新顶层包必须登记分层；src 不得导入 app/eval | 已完成 |
| T14 | D1–D5 复审修复 | P0 | Dense 指纹/模型/维度校验、测试非默认值、路由回退、level clamp、空 chunks、dense.enabled 接线 | 已完成 |

## 待确认（需要产品/架构决策）

| ID | 事项 | 选项 | 影响 | 状态 |
|---|---|---|---|---|
| D1 | GLOBAL 检索的 `top_n=60`、`relevance>0.2` 是否配置化 | 保持硬编码 / 提升为 `graph_global` 配置并设默认值 | 配置面扩大，但可按语料调优 | 已完成：`prefilter_top_n` / `relevance_threshold` |
| D2 | `QueryRouter` 的 LLM 路由模式是否保留 | 删除（无入口可达）/ 增加配置开关并接线 | 删除减少代码；保留需要新增配置与测试 | 已完成：`router.use_llm` 接线 |
| D3 | Dense 索引是否持久化 | 删除 `save/load` 与 README 声明 / 接入流水线产出 `dense.index` | 删除最简；接线是功能扩展。若接线，`dense_chunks.json` 必须与 `chunks.json` 同序全量，否则按文件位置归一后的 `chunk_index` 会与图谱 `source_chunks` 错位 | 已完成：`build-dense` / `--with-dense` / 启动优先加载 |
| D4 | `graph_global.search(community_level=...)` 与预筛索引层级不一致 | 保持调用约定 / 按请求层级重建索引 | 当前无调用方传入覆盖值 | 已完成：每层独立 BM25 索引 |
| D5 | `app.py` 的全局 Agent + 每请求 history 快照 | 保持现状 / 按会话维护 history / 每请求独立 Agent | 影响多用户并发语义与内存占用 | 已完成：`gr.State` 按会话隔离 |

## 约束

- 不引入新依赖，除非有明确收益且能通过 CI。
- 不为形式统一合并语义不同的概念。
- 不为了减少行数牺牲可读性。
- 每批提交保持可独立回滚。
