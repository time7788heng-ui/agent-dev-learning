---
stage: 02
status: draft
tags: [agent-loop, state-machine, termination]
updated: 2026-12-24
related_lab: ../../02-labs/lab02-min-harness/
---

# Agent Loop 是状态机

## 一句话定义

Agent Loop 不是 `while True` 加一堆布尔标志，而是一个显式状态集合和转移规则：每一步系统处于某个明确状态，根据模型输出、工具结果和验收判定转移到下一个状态，直到进入终止状态。

## 为什么需要它

用状态机建模，才能回答面试官最常追问的几件事：

- 怎么防止无限循环？→ 最大轮次 + 超时 + 进入终态的转移条件
- 怎么支持审批挂起？→ 增加 `WAITING_APPROVAL` 状态，而不是塞布尔标志
- 怎么恢复？→ 持久化当前状态和上下文，从断点继续
- 怎么观测？→ 每次状态转移都是一条可记录的 Trace 事件

## 最小状态集

```python
from enum import Enum

class State(str, Enum):
    INIT = "init"					  # 初始状态，刚创建任务、消息列表初始化完毕，还没开始跑。
    PLANNING = "planning"               # 调模型，等待决策
    EXECUTING_TOOL = "executing_tool"   # 执行工具,在本地执行对应的函数
    OBSERVING = "observing"             # 回注结果，检查验收条件
    COMPLETED = "completed"			   # 整个 Agent 任务正常结束，输出最终答案，停止循环。
    FAILED = "failed"				   # 异常终止：模型报错、工具调用异常、参数错误、超限、校验失败等。
```

后续可以扩展：

- `WAITING_APPROVAL`：危险操作挂起等待人工确认
- `COMPACTING`：上下文压缩
- `RECOVERING`：从 checkpoint 恢复

>- `State.INIT` 本质既是枚举实例，又等价字符串 `"init"`
>- 序列化到 JSON、存数据库、日志打印，直接就是字符串，不用额外处理
>- 有类型约束：只能是这 6 个合法值，写错 IDE / pydantic 会报错，避免魔法字符串硬编码

## 最小转移逻辑

```python
while state not in (State.COMPLETED, State.FAILED):
    if state == State.INIT:
        state = State.PLANNING

    elif state == State.PLANNING:
        response = call_model(messages, tools)
        if response.has_tool_calls:
            state = State.EXECUTING_TOOL
        else:
            state = State.OBSERVING  # 不直接宣布完成，先验收

    elif state == State.EXECUTING_TOOL:
        results = execute_tools(response.tool_calls)
        messages.extend(results)
        state = State.OBSERVING

    elif state == State.OBSERVING:
        if acceptance.check(task, messages):
            state = State.COMPLETED
        elif turns >= max_turns:
            state = State.FAILED
        else:
            turns += 1
            state = State.PLANNING
```

关键点：

- 模型不再调用工具时，**不直接返回成功**，而是进入 `OBSERVING` 做验收。
- 终止条件由三者联合决定：**最大轮次 + 模型无工具调用 + 验收条件通过**。
- 验收不通过且未达最大轮次，就回到 `PLANNING` 让模型继续修正。

## 与事件模型的关系

阶段二先用显式状态机把流转跑通。阶段四读 Pi 时会看到，生产级 Harness 会把状态变化进一步做成**事件流**（`agent_start → turn_start → tool_start/tool_end → agent_end`），方便订阅、Trace 和 UI 渲染。状态机是骨架，事件是对状态变化的可观测表达。

## 常见误解

- **误解 1：`while True` 加 `if` 也能跑。**
  能跑 demo，但一旦要加审批、超时、恢复、评测，就会变成散落的布尔标志和嵌套判断，无法维护也无法解释。
- **误解 2：模型说“完成了”就可以退出。**
  不行。必须走验收条件判定，不通过就继续或标记失败。
- **误解 3：最大轮次是唯一终止条件。**
  最大轮次是熔断兜底，正常终止应来自验收通过或明确的失败判定。

## 自检问题

- 为什么 `OBSERVING` 状态要单独拆出来，而不是工具执行完直接回 `PLANNING`？
  - 工具执行完不等于任务完成。`OBSERVING` 负责**解耦“执行”与“验收”**：把工具结果回注后，先检查验收条件和终止条件，再决定是完成、失败还是回到 `PLANNING`。
  - 这样“模型不调工具”不会直接等于“任务完成”，必须经过独立验收。
- 如果模型一直不调用工具但验收也不通过，Loop 会怎么结束？
  - 每次 `OBSERVING` 验收不通过且未达上限，会回到 `PLANNING` 并递增轮次/尝试计数。
  - 达到 `max_turns`、超时或连续无工具调用阈值后，进入 `FAILED` 熔断。不会无限循环。
- 增加人工审批功能，你会加什么状态、改哪些转移？
  - 增加 `WAITING_APPROVAL`（可再加 `APPROVED` / `REJECTED` 的结果处理）。
  - 在 `EXECUTING_TOOL` 前先检查权限策略：需要审批则保存 checkpoint，转 `WAITING_APPROVAL` 并挂起。
  - 人工批准 → 转回 `EXECUTING_TOOL` 或直接执行；人工拒绝 → 把“拒绝”作为错误 observation 回注，转 `OBSERVING` / `PLANNING`。
  - 等待审批还要有超时和取消路径。

## 关联

- 概念：[what-is-harness.md](https://what-is-harness.md/)
- 概念：[acceptance-criteria.md](https://acceptance-criteria.md/)
- 概念：[trace-vs-log.md](https://trace-vs-log.md/)
- Lab：[lab02-min-harness](https://../02-labs/lab02-min-harness/README.md)