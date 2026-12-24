---
stage: 02
status: draft
tags: [tool-calling, function-calling, messages]
updated: 2026-12-24
related_lab: ../../02-labs/lab02-min-harness/
---

# 工具调用循环（Tool Calling Cycle）

## 一句话定义

模型不会直接执行工具，它只输出“我要调用哪个工具、参数是什么”的结构化请求；Harness 负责校验、执行、把结果作为 `tool` 消息追加回 `messages`，再次调用模型，如此循环。

## 为什么需要它

这是 Agent Loop 的物理基础。不理解这个循环，就分不清：

- 模型输出的是“文本”还是“工具调用请求”
- 谁真正执行了工具（是你的代码，不是模型）
- 工具结果为什么要带 `tool_call_id` 回注
- 工具失败为什么也应该喂回模型，而不是直接让程序崩掉

## 最小过程

```text
1. 发送 messages + 工具清单（名字、描述、参数 Schema）给模型
2. 模型返回 assistant 消息，可能带 tool_calls
3. Harness 检查工具在白名单内，用 Pydantic 校验参数
4. Harness 执行工具，得到结果或错误
5. 把结果包装成 role="tool" 的消息，带上 tool_call_id，追加到 messages
6. 再次调用模型
7. 直到模型不再请求工具，或触发终止/验收条件
```

>`assistant消息`：**角色是 assistant 的 message 对象**，是模型返回给你的一条对话消息； `tool_calls`：是挂在这条 assistant 消息里面的一个可选数组，代表**模型决定不去直接回答文字，而是让你本地执行某个工具 / 函数**。
>
>例 1：普通回答，不带 tool_calls
>
>```json
>{
>  "role": "assistant",
>  "content": "南京今天气温24度，晴天。"
>}
>```
>
>例 2：工具调用模式
>
>```json
>{
>  "role": "assistant",
>  "content": null,
>  "tool_calls": [
>    {
>      "id": "call_001",
>      "type": "function",
>      "function": {
>        "name": "get_weather",
>        "arguments": "{\"city\":\"南京\"}"
>      }
>    }
>  ]
>}
>```

## 最小例子

模型返回：

```json
{
  "role": "assistant",
  "tool_calls": [
    {
      "id": "call_001",
      "name": "read_file",
      "arguments": { "path": "README.md" }
    }
  ]
}
```

Harness 执行后回注：

```json
{
  "role": "tool",
  "tool_call_id": "call_001",
  "content": "{\"path\":\"README.md\",\"content\":\"# Agent 学习仓库...\"}"
}
```

`tool_call_id` 用于把结果与上一次的调用一一对应，尤其是并行调用多个工具时不能丢。

## 工具失败的两种处理

- **校验失败**（不在白名单、缺字段、类型错、越界路径）：不要抛异常中断 Loop，而是返回 `is_error=true` 的工具结果，让模型看到错误并自行修正。
- **执行异常**（文件不存在、超时）：同样包装成错误 observation 回注，同时记入 Trace。只有真正不可恢复的系统故障才终止任务。

这对应“工具失败也是 observation，而不是程序崩溃”的 Harness 原则。

## 常见误解

- **误解 1：模型自己执行了工具。**
  没有。模型只生成结构化请求，执行发生在你的 Harness 里。
- **误解 2：工具结果不用带调用 ID。**
  多工具调用时会导致结果对不上请求。必须带 `tool_call_id`。
- **误解 3：工具报错就应该立刻终止任务。**
  大多数参数错误和执行错误应该回注给模型，让它有机会重试或换方案。
- **误解 4：模型不请求工具就代表任务完成。**
  不一定。它可能过早放弃或错误声称完成，需要验收条件判定。

## 自检问题

- 工具调用中，模型和 Harness 各自负责哪一步？
  - **模型**：根据 `messages` 和工具清单，输出结构化的工具调用请求（工具名、参数、调用 ID），或普通回复。
  - **Harness**：检查白名单、用 Pydantic 校验参数、执行工具、捕获结果或错误、包装成带 `tool_call_id` 的 `tool` 消息追加回 `messages`、记录 Trace，再次调用模型。
- 为什么工具调用失败通常要回注给模型，而不是直接抛异常？
  - 工具失败（缺字段、类型错、路径越界、文件不存在）是一种 **observation**。回注给模型，它有机会修正参数、换工具或换方案。
  - 直接抛异常会中断循环，丢掉让模型自纠的机会；真正不可恢复的系统故障才终止任务。
- `tool_call_id` 在什么场景下最容易被忽略但最容易出错？
  - **并行调用多个工具**，或异步执行、调用结果乱序返回时。结果必须通过 `tool_call_id` 对应到具体那次调用，否则模型会把结果张冠李戴。
- 工具结果会消耗上下文窗口吗？为什么？
  - 会。工具结果作为 `role: "tool"` 的消息进入 `messages`，和 system、历史对话一样占用窗口。而且文件内容、搜索结果往往很大，是窗口消耗的大头。

## 关联

- 概念：[what-is-harness.md](https://what-is-harness.md/)
- 概念：[loop-as-state-machine.md](https://loop-as-state-machine.md/)
- 阶段一概念：[messages-and-tokens.md](https://../01-python-engineering/messages-and-tokens.md)
- Lab：[lab02-min-harness](https://../02-labs/lab02-min-harness/README.md)