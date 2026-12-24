---
stage: 01
status: draft
tags: [llm-api, messages, token, context-window]
updated: 2026-12-22
related_lab: ../../02-labs/lab01-tool-service/
---

# Messages 与 Token

## 一句话定义

LLM API 的输入不是一句“字符串”，而是一个按 `role` 区分的 `messages` 列表；Token 是模型处理文本的最小单位，上下文窗口是一次调用能容纳的 Token 上限。

## 为什么需要它

Agent Loop 的每一步，本质上都是在操作这个 `messages` 列表：追加用户输入、追加模型的工具调用请求、追加工具执行结果，然后把整个列表再次发给模型。

如果不理解两件事，后面一定会踩坑：

1. **模型本身不记状态**：它不是“记得上一轮”，而是你每次把历史 `messages` 重新发给它。
2. **窗口是有限预算**：工具返回结果、历史对话、系统提示都在消耗同一个窗口。窗口满了，要么报错，要么模型开始遗忘早期关键信息——这就是后面要学 Compaction 的根本原因。

## 在计划中的位置

- 阶段一：理解 API 输入结构，为写工具服务打底
- 阶段二：手写 Agent Loop 时，操作的就是 `messages`
- 阶段四：Pi 的 Compaction 和会话树，都是围绕“如何管理 messages 历史”设计的

对应 Lab：[lab01-tool-service](../../02-labs/lab01-tool-service/README.md)

## 最小例子

>Messages是带类型的消息数组，这样才会分清该执行还是该回答、也能承载工具调用。

一个包含四种角色的最小对话数组：

```json
[
  {
    "role": "system",
    "content": "你是一个文件分析助手。只允许读取 workspace 目录下的文件。"
  },
  {
    "role": "user",
    "content": "读取 hello.txt 的内容"
  },
  {
    "role": "assistant",
    "content": "我将调用 read_file 工具读取 hello.txt。",
    "tool_calls": [
      {
        "id": "call_001",
        "name": "read_file",
        "arguments": { "path": "hello.txt" }
      }
    ]
  },
  {
    "role": "tool",
    "tool_call_id": "call_001",
    "content": "hello agent"
  }
]
```

各 role 的作用：

| role        | 作用                         | 谁产生       |
| :---------- | :--------------------------- | :----------- |
| `system`    | 设定身份、约束、工具使用规则 | 开发者/应用  |
| `user`      | 用户的任务或追问             | 用户         |
| `assistant` | 模型的回复，或工具调用请求   | 模型         |
| `tool`      | 工具执行结果，回注给模型     | 你的 Harness |

Token 与窗口：

- Token 不等于字数。中文、英文、代码的切分方式不同，粗略可以理解为“模型处理文本的最小片段”。
- 上下文窗口是一次请求里 `system + 历史 messages + 本次输入 + 工具结果 + 模型输出预留` 的总预算。
- 工具返回一段很长的文件内容，会直接占掉大量窗口；多轮对话也会不断累积。

## 一次完整往返数据流

```
① 你构造 messages = [system, user]
        ↓
② POST /chat/completions  (输入 2 条)
        ↓
③ 模型返回 assistant + tool_calls: [call_001 read_file("hello.txt")]
        ↓
④ 你把这条 assistant 原样 append 进 messages
        ↓
⑤ Harness 解析 tool_calls → 校验参数（Pydantic）→ 检查路径边界 → 真的读文件
        ↓
⑥ 你把结果 append 成一条 tool 消息（tool_call_id = "call_001"）
        ↓
⑦ 再次 POST  (这次输入 4 条：system, user, assistant, tool)
        ↓
⑧ 模型看到工具结果，生成最终回答 assistant("hello.txt 的内容是 hello agent")
```

- **第 ④ 步 “原样 append” 很关键**。你不能只 append `tool` 消息而丢掉那条带 `tool_calls` 的 `assistant` 消息 —— 否则 `tool_call_id` 找不到宿主，请求非法。
- **第 ⑤ 步才是工具真正执行的地方**。模型从来没有执行过任何东西，它只是输出了一个 JSON 结构。执行是你的代码做的。这是理解 Agent 安全的起点：模型输出的是**意图**，不是**动作**。

## 常见误解

- **误解 1：上下文窗口等于“字数限制”。**
  不是。它是 Token 预算，代码、JSON、中文的 Token 密度不同，不能按字数简单换算。
- **误解 2：模型会永久记住上次对话。**
  API 是无状态的。你看到“它记得”，是因为你的程序把历史 `messages` 又发了一遍。
- **误解 3：工具返回结果不占上下文。**
  工具结果作为 `tool` 消息进入 `messages`，当然占窗口，而且往往是大头。
- **误解 4：窗口满了模型会自动忘掉最旧的内容然后继续。**
  不同实现行为不同。生产系统必须自己设计截断、摘要或 Compaction，不能赌模型行为。
- **`system` 不是 “每轮都要发” 的新东西，它是每轮重发的同一段。** 它每轮都计费。
- **`tool` 消息不能凭空出现**，它必须能对应到前面某条 `assistant` 消息里声明过的 `tool_calls[].id`，否则 API 直接报 400。

## 自检问题

- 为什么说模型本身不保存对话状态？那“多轮对话”是怎么实现的？
  - 因为每次 API 调用都是一次独立的、无状态的前向计算：输入一段 token 序列，输出一段 token 序列。所谓 “多轮”，是 Harness 每轮把**全部历史 messages 重新拼接**后发送。状态保存在你的程序里（内存、数据库、会话文件），不在模型里。

- `tool` 消息为什么必须带上 `tool_call_id`？
  - 因为一次 assistant 消息可以声明多个工具调用，回注结果时必须能一对一映射回具体的调用。id 是唯一可靠的对应关系；没有它，模型无法区分哪个结果属于哪个参数组合，也无法处理乱序或并发返回。
- 如果工具返回了一个 5 万字的文件，可能引发什么问题？
  - 成本尖峰、逼近或超窗口导致 400、被静默截断导致模型基于残缺信息给出 “看起来正常但错误” 的结论，以及把真正重要的早期约束挤出去。
- 上下文窗口快满时，为什么不能简单把最早的消息全部删掉？
  - 因为最早的消息往往包含 `system` 约束、原始任务目标、关键前提条件。删掉它们会导致行为漂移（忘记约束、忘记目标、重复提问）。正确做法是**有损但保信息**：把早期对话压缩成摘要、保留结构化事实（任务目标、已确认结论、未完成待办），而不是按时间顺序硬切。这就是 Compaction 要解决的问题 —— 压缩的目标不是变短，是**在变短的同时不丢决策所需的信息**。

## 关联

- 概念：[pydantic-schema.md](pydantic-schema.md/)
- Lab：[lab01-tool-service](https://../02-labs/lab01-tool-service/README.md)
- 后续：阶段二 `loop-as-state-machine.md`、阶段四 `compaction-and-risk.md`