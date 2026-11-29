# ADR-0007: Agent 轮次记账归一

- 状态：Accepted
- 日期：2026-11-30
- 相关：T7 / E9

## 背景

`ExpertAgent.chat` 与 `chat_stream` 各自重复实现用户消息追加、检索调用、assistant 元数据、历史裁剪；`_format_global_answer` 只是 `global_answer + source_note` 的一行包装。Agent 又在构造器中硬编码 `HybridRetriever(settings)`，导致离线测试必须替换属性或构造真实检索链路。

## 决策

1. 引入 `_start_turn(query)` 与 `_finish_turn(answer, result)`：
   - 开始轮次时追加 user 消息并执行检索；
   - 结束轮次时统一写入 assistant 消息、`query_type`/`routing_confidence` 元数据并裁剪历史。
2. `chat` 与 `chat_stream` 只保留“如何得到答案”的差异（一次性生成 vs 逐 token 流式；GLOBAL 直接使用 Map-Reduce 答案）。
3. 删除 `_format_global_answer`。
4. `ExpertAgent.__init__` 增加可选 `retriever` 参数（默认 `HybridRetriever(settings)`），与已有的 `llm` 注入保持一致，测试可注入 `FakeRetriever`。
5. 新增 `tests/unit/test_agent.py`：本地/全局、同步/流式、历史裁剪、reset、initialize 委托。

## 后果

- 两个对话入口的记账行为由同一组方法保证，新增入口不会漏掉元数据或裁剪。
- `app.py` 仍使用全局单例 Agent + 每请求 history 快照来隔离并发；本轮不改变 UI 并发模型，只在任务池中保留决策项。
