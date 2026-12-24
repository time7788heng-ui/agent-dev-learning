---
stage: 02
status: draft
tags: [state, checkpoint, resume, persistence]
updated: 2026-12-24
related_lab: ../../02-labs/lab02-min-harness/
---

# 短期状态与持久化状态

## 一句话定义

短期状态是当前这一轮发给模型的 `messages` 上下文（在内存里）；持久化状态是落盘的 checkpoint，记录恢复执行所需的全部信息（messages、当前状态、轮次、任务、游标等）。两者职责不同，不能混在一起。

## 为什么需要分离

- **短期状态决定模型这一轮看到什么**：它应该只包含模型决策需要的内容，不应该把内部调试信息、所有历史 Trace 全塞进去。
- **持久化状态决定进程挂了之后从哪恢复**：它需要足够完整，让 Harness 能重建现场并继续跑。
- 混在一起的常见后果：要么恢复不了，要么把不该给模型看的东西塞进上下文，浪费窗口甚至干扰决策。

## checkpoint 最小内容

```json
{
  "task": "读取 README.md，找到第一个标题，写入 output.txt",
  "state": "OBSERVING",
  "turns": 3,
  "step_id": 6,
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "..."},
    {"role": "assistant", "tool_calls": [...]},
    {"role": "tool", "tool_call_id": "...", "content": "..."}
  ]
}
```

恢复时读取 checkpoint，恢复 `messages`、`state`、`turns`、`step_id`，然后从断点状态继续循环。

## 恢复的一个关键认知

不需要保存模型内部的“推理状态”。恢复后重新调用模型即可，模型会根据恢复的 `messages` 继续决策。Harness 需要保存的是**可观察、可重放的执行现场**，不是不可见的模型内部状态。

## 线性持久化 vs 会话树

阶段二先做线性 checkpoint（一条时间线，从最近一个断点恢复）。阶段四读 Pi 源码时会对比它的会话树设计：JSONL + `id` / `parent` 指针，可以回退到任意历史节点并从那里分叉重跑。那是更高级的持久化形态，先把线性版跑通再理解树形。

## 常见误解

- **误解 1：持久化就是把整个 Python 对象 pickle 下来。**
  更推荐结构化 JSON，字段清晰、可读、可调试、可做评测。
- **误解 2：checkpoint 越全越好，把所有 Trace 都放进去。**
  Trace 用于观测和评测，checkpoint 用于恢复上下文和状态，二者可以分开存储、用 step_id 关联。
- **误解 3：恢复就是从第一步重新跑。**
  那样叫重试，不叫 resume。resume 是从断点状态继续，避免重复已完成的工具副作用。

## 自检问题

- 为什么“模型上下文 messages”和“checkpoint”不能简单视为同一个东西？
  - **受众和职责不同**：`messages` 是给模型这一轮看的上下文，应该精炼，不应塞入内部调试字段或全量 Trace；checkpoint 是给 Harness 崩溃/中断后恢复现场用的，需要完整保存 `state`、`turns`、`step_id`、`messages` 等。
  - **生命周期不同**：`messages` 在内存，进程结束就没了；checkpoint 要落盘跨进程存活。
  - 混在一起会导致上下文被污染膨胀，或恢复信息不足。
- 恢复时为什么不需要保存模型内部推理状态？
  - LLM API 是无状态的，模型内部推理/激活本来就不会返回，也无法保存。恢复时把持久化的 `messages` 和状态重新发给模型，它就能基于当前上下文继续决策。
  - Harness 保存的是**可观察、可重放的外部执行现场**。
- 如果已经执行过一次有副作用的 `write_file`，resume 时要特别小心什么？
  - **重复执行副作用**。如果断点恢复到执行前，可能再写一次；如果恢复点没记录已执行的 `tool_call_id` / `side_effect_id`，会出现重复写入、重复扣款、重复发邮件等非幂等问题。
  - 需要记录已执行调用 ID、设计幂等或去重，并从“副作用完成之后”的安全点恢复。

## 关联

- 概念：[loop-as-state-machine.md](https://loop-as-state-machine.md/)
- 概念：[what-is-harness.md](https://what-is-harness.md/)
- Lab：[lab02-min-harness](https://../02-labs/lab02-min-harness/README.md)
- 后续：阶段四 Pi 会话树