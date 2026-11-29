# ADR-0006: 用 AST 测试固化分层与无环约束

- 状态：Accepted
- 日期：2026-11-30
- 相关：T6 / E8 / ADR-0001

## 背景

ADR-0001 定义的单向分层此前只存在于文档与评审习惯中。后续并行开发无法从 CI 获得反馈，跨层依赖或循环导入可能在一次“顺手 import”中重新出现。

## 决策

新增 `tests/unit/test_architecture.py`，用标准库 `ast` 扫描 `src/**/*.py` 的内部 import：

1. **无环**：对 `src` 模块依赖图做 DFS，任何环都失败。包内合法 re-export（如 `from . import chunker`）不产生自环；`from . import x` 只记录 `x` 子模块，不额外记录父包，避免 `pkg -> sub -> pkg` 假环。
2. **分层**：`config/utils`(0) → `document`(1) → `extraction`(2) → `graph`(3) → `retrieval`(4) → `agent`(5)。非组合根模块只能导入同层或更低层；`src.main` 是组合根，豁免。
3. **组合根隔离**：任何 `src` 模块不得导入 `src.main`、`app` 或 `eval`。
4. **分层登记**：所有 `src` 顶层包必须出现在 `LAYERS` 中；新增顶层包而不更新层表会使测试失败，强制走 ADR 评审。
5. 测试随 `pytest` 在 CI 执行，不需要额外工具或服务；包含合成违规/环与自环 canary，防止扫描逻辑退化后“空转通过”。

## 后果

- 新增跨层能力时，要么把依赖放到更低层，要么新增 ADR 并显式调整层表。
- 函数体内的延迟 import 同样被扫描，无法用局部 import 绕过约束。
- 包内 re-export（`from . import chunker`）是允许的；它不会被当作自环或依赖边。
- `app.py` 与 `eval/run_eval.py` 是仓库级组合根，不在 `src` 扫描范围内；它们可以依赖任意 `src` 层，但 `src` 不能反向依赖它们。
- 动态导入（`importlib.import_module("src.main")`）无法被静态 AST 守卫捕获，仍依赖评审。
