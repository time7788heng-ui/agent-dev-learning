---
stage: 02
status: draft
tags: [trace, observability, eval]
updated: 2026-12-24
related_lab: ../../02-labs/lab02-min-harness/
---

# Trace 与普通日志的区别

## 一句话定义

普通日志是扁平的文本行，主要用于排错；Trace 是**结构化、按步骤/事件层级组织的执行记录**，用于还原 Agent 每一步做了什么、为什么做、参数从哪来，并作为评测和审计的依据。

## 为什么需要 Trace

Agent 的行为是非确定性的，不能靠断点或“看最终答案”理解它。你需要 Trace 回答三个问题：

1. 第几步调用了什么工具？
2. 参数是模型生成的还是用户指定的？
3. 状态怎么转移的，在哪一步开始跑偏？

后续阶段三的 Trace 断言、首错定位、失败回放，全部建立在结构化 Trace 之上。

## 最小 Trace 事件

```json
{
  "event_type": "tool_execution_end",
  "step_id": 3,
  "state": "EXECUTING_TOOL",
  "tool_name": "read_file",
  "args": {"path": "README.md"},
  "args_source": "model_generated",
  "policy_decision": "allowed",
  "tool_result_summary": "ok, 1200 chars",
  "timestamp": "2026-12-24T10:00:00Z"
}
```

关键字段说明：

| 字段                  | 作用                                                         |
| :-------------------- | :----------------------------------------------------------- |
| `event_type`          | 区分 turn_start、tool_execution_start/end、checkpoint_saved、error 等 |
| `step_id`             | 唯一定位执行步骤，便于断言和回放                             |
| `state`               | 记录事件发生时的状态机状态                                   |
| `tool_name` / `args`  | 调用了什么、传了什么                                         |
| `args_source`         | 模型生成还是用户指定（后续防注入、审计的关键）               |
| `policy_decision`     | 放行 / 拒绝 / 待审批（阶段五会升级为三值判定）               |
| `tool_result_summary` | 工具结果摘要，避免 Trace 过大                                |

## 层级关系（预告）

阶段二可以先用扁平事件列表 + `step_id` 关联。生产级 Harness（如 Pi）会做成嵌套事件流：

```text
agent_start
  turn_start
    tool_execution_start
    tool_execution_end
  turn_end
  compaction_start
  compaction_end
agent_end
```

这种层级让“一次 Agent 运行包含若干轮，每轮包含若干工具调用”的结构一目了然，也方便订阅和 UI 展示。

## 常见误解

- **误解 1：`print` 或普通 log 就是 Trace。**
  普通日志是给人看的文本；Trace 是给程序和评测器用的结构化数据。
- **误解 2：只记录最终输出就够了。**
  最终输出可能正确，但中间可能越权、绕路、重复操作。评测和审计必须看轨迹。
- **误解 3：Trace 要保存完整工具大输出。**
  应保存摘要、哈希或引用路径，避免 Trace 文件失控膨胀。

## 自检问题

- 为什么 Agent 评测不能只看最终答案，还需要 Trace？
  - 最终答案正确不代表过程正确。Agent 可能越权访问了文件、传了幻觉参数、重复执行操作、绕过了审批、走了很多无效步骤。
  - Trace 记录工具选择、参数来源、状态转移和策略判定，才能做**轨迹断言、首错定位、安全审计和失败回放**。
- `args_source` 字段在安全审计里为什么重要？
  - 它区分参数是**模型生成**还是**用户指定/系统注入**。
  - 如果敏感参数（路径、命令、金额、收件人）来自模型或不可信输入，可能意味着提示注入、越权尝试或幻觉；审计时能定位“这个危险动作是谁驱动的”。
  - 也便于排查“模型改了用户原始要求”的情况。
- Trace 和 checkpoint 的职责有什么不同？能否用同一个文件？
  - **Trace**：append-only 的事件记录，面向观测、评测、审计、回放，通常按 step/event 组织。
  - **checkpoint**：某一时刻的完整恢复现场，面向 resume，包含 messages、state、turns、step_id 等。
  - 技术上可以放同一个文件，但**不建议混在一起**：职责不同，Trace 会越来越大、包含敏感/调试信息，checkpoint 需要稳定快照。建议分开存，用 `step_id` 或运行 ID 关联。

## 关联

- 概念：[loop-as-state-machine.md](https://loop-as-state-machine.md/)
- 概念：[what-is-harness.md](https://what-is-harness.md/)
- Lab：[lab02-min-harness](https://../02-labs/lab02-min-harness/README.md)
- 后续：阶段三 Trace 断言与首错定位