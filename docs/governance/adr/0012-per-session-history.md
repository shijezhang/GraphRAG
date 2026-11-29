# ADR-0012: Gradio 按会话隔离对话历史

- 状态：Accepted
- 日期：2026-11-30
- 相关：D5

## 背景

`app.py` 全局持有一个 `ExpertAgent`，所有浏览会话共享它的 `history`。原实现每个请求把 `agent.history` 换成 `list(agent.history)` 的副本再写回，试图规避并发串历史。这既依赖请求之间的赋值时序，也会让不同会话的上下文互相污染；Gradio 本身已提供按会话隔离的 `gr.State`。

## 决策

1. `ExpertAgent.chat/chat_stream/reset` 增加可选 `history: list[Message] | None`；缺省仍使用 `self.history`，CLI 行为不变。
2. 内部 `_start_turn/_finish_turn/_build_history/_resolve_history` 统一接受目标 history；裁剪使用 `del target[:...]` 原地修改，保持外部列表引用稳定。
3. `app.py` 新增 `agent_history_state = gr.State([])`，每个浏览器会话独立：
   - `respond(message, chat_history, meta, agent_history)` 把 `agent_history` 传给 `chat_stream`；
   - 每次 yield 同步 state；
   - `reset_fn(agent_history)` 清空该会话历史；
   - 删除全局 `agent.history` 快照替换逻辑。
4. 路由置信度从该会话 `agent_history[-1].metadata` 读取，而非全局 `agent.history`。
5. 新增单元测试：外部 history 的读写、流式写入、裁剪、reset；`app.py` 通过 `py_compile` 语法校验。

## 后果

- 并发用户各自拥有独立对话记忆；共享的 Agent/retriever/LLM 客户端只承载无状态检索与生成。
- CLI `graphrag chat` 继续使用 Agent 自身的 `self.history`，行为不变。
- Gradio 的 `gr.State` 是进程内、按会话的内存状态；多副本部署需要粘性会话或外部会话存储，这不在当前单机部署范围内。
