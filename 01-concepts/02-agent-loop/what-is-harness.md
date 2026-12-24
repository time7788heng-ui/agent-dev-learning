---
stage: 02
status: draft
tags: [harness, agent-loop, architecture]
updated: 2026-12-24
related_lab: ../../02-labs/lab02-min-harness/
---

# Harness 是什么

## 一句话定义

Harness 是模型之外、让模型能够可靠完成任务的整套**外围管控系统**。一句话概括：**Agent = Model + Harness**。模型决定能力上限，Harness 决定这个上限能否稳定兑现。

## 为什么需要它

模型本身只会根据输入生成 token，它不会自己：

- 读写文件、执行命令、调用外部 API
- 记住上一轮对话（API 是无状态的）
- 拦截危险操作、防止无限循环
- 在进程崩溃后从断点恢复
- 判断任务是否真的完成

这些“模型之外的一切”，就是 Harness 的职责。开发岗面试反复问 Harness，本质上是在问：**你如何让一个不确定的模型，在确定的生产环境里可控地干活。**

## Harness 包含哪些层

| 层                  | 解决的问题                                                 |
| ------------------- | ---------------------------------------------------------- |
| Agent Loop / 状态机 | 模型决策 → 工具执行 → 结果回注 → 下一步，怎么转、怎么停    |
| 工具层              | 工具白名单、Pydantic Schema 校验、只读/可变分类、权限审批  |
| 状态管理            | 短期 messages 与持久化 checkpoint 分离，支持 resume / 回放 |
| 上下文管理          | 窗口预算、截断、Compaction（上下文压缩），防止遗忘与溢出   |
| 观测与评测          | 结构化 Trace、Trace 断言、回归集、CI 门禁                  |
| 治理与隔离          | 三值权限、审批、超时、熔断、Docker/沙箱、资源限制          |

阶段二要手写的是其中最小闭环：**状态机 Loop + 工具层 + Trace + checkpoint/resume + 验收条件**。权限审批、完整沙箱、Compaction 评测会在后续阶段补。

> **短期messages:**当前这一轮准备发给模型的对话列表，放在**内存里**，程序一关就没了
>
> **持久化 checkpoint：**把当前执行现场写到硬盘上的存档文件，写到磁盘，程序崩溃、电脑重启文件还在，下次可以读回来接着跑。
>
> >短期 `messages` 的职责是：**给模型看，决定下一步**。
> >持久化 checkpoint 的职责是：**给 Harness 恢复现场用**。
>
> **resume :断点续跑**
>
> - ```
>   第1步：模型决定 read_file("README.md")
>   第2步：工具返回 README 内容
>   第3步：模型决定 write_file("output.txt", "# xxx")
>   第4步：进程被杀 / 断电 / Ctrl+C
>   ```
>
> - 如果没有 checkpoint：重新运行只能从第1步开始，前面白做。
>
> - 如果有 checkpoint：第3步完成后已经写了 `checkpoint_003.json`，下次：
>
> - ```powershell
>   python run.py --resume
>   ```
>
> - Harness 读取最近 checkpoint，恢复 `messages`、`state`、`turns`、`step_id`，从第4步附近继续，而不是从第1步重来。
>
> - 一句话：**resume 是“继续玩”，不是“重新开档”。**
>
> **replay:**回放  按记录把发生过的事再走一遍，用于查看/调试/对比。



## 和 LangChain / 框架的关系

- 框架（LangChain 等）提供的是**积木和工具集**：模型适配、工具封装、图编排。
- Harness 是**工程管控层**：你如何约束、观测、恢复、评测这个系统。
- 会用框架不等于会做 Harness；面试官更容易追问“你的 Loop 怎么防无限循环”“状态怎么恢复”“你怎么知道 Agent 做对了”。

## 在计划中的位置

- 阶段一：Lab01 只做了 Harness 的“工具层”一角（Schema + 路径边界 + Docker 隔离）。
- 阶段二：手写最小 Harness（Lab02），把 Loop、状态、Trace、恢复、验收串起来。
- 阶段四：精读 Pi 的 `pi-agent-core`，看生产级 Harness 如何做事件模型、Compaction、会话树。
- 阶段五：用 OpenHarness 补三值权限与沙箱治理，形成简历项目。

对应 Lab：[lab02-min-harness](../../02-labs/lab02-min-harness/README.md)

## 最小结构示意

```text
用户任务
  ↓
Agent Loop（状态机）
  ├─ 调模型：生成回复或工具调用请求
  ├─ 工具层：白名单 + Schema 校验 + 边界检查
  ├─ 回注结果：tool 消息进入 messages
  ├─ Trace：结构化记录每一步
  ├─ Checkpoint：落盘，可恢复
  └─ 验收条件：不信模型自述，代码判定
  ↓
完成 / 失败（熔断）
```

## 常见误解

- **误解 1：Harness 就是 LangChain。**
  框架只是组件库，Harness 是你围绕模型设计的整套控制与治理逻辑。
- **误解 2：模型够强就不需要 Harness。**
  模型越强，能调用的工具越多、动作越大，越需要白名单、审批、Trace、熔断和恢复。
- **误解 3：能跑通 demo 就等于有 Harness。**
  Demo 往往只关心“模型答出来”，Harness 关心“失败时能看见、能恢复、能阻断”。
- **误解 4：Docker 就是完整沙箱治理。**
  容器只是隔离基础，还需要权限、只读挂载、非 root、网络限制、超时与销毁策略。

## 自检问题

- 为什么说“模型决定上限，Harness 决定下限”？
  - **上限**：模型能力决定它能理解多复杂任务、能否正确选择工具和生成合理参数。
  - **下限**：Harness 决定这个能力在真实环境中能不能稳定兑现——有没有 Schema 校验、白名单、边界检查、最大轮次、超时、Trace、恢复、验收。模型再强，没有这些约束也会出现越权、死循环、静默失败。
- 工具调用、状态恢复、防止无限循环、Trace 评测分别属于 Harness 的哪一层？
  - **工具调用**：工具层 + Loop 执行阶段（白名单、Pydantic Schema、执行与回注）
  - **状态恢复**：状态管理层（checkpoint/resume、messages 与持久化状态分离）
  - **防止无限循环**：Loop 控制层（显式状态机、最大轮次、超时、熔断、验收终止）
  - **Trace 评测**：观测与评测层（结构化 Trace、Trace 断言、回归集、CI 门禁）
- 你现在写的 Lab01 补上了 Harness 的哪一部分？还缺什么？
  - **补上了**：工具层的一部分——`read_file` / `write_file` 的 Pydantic Schema 校验、workspace 路径边界、Docker 隔离与 `-v` 挂载边界。
  - **还缺**：Agent Loop/状态机、工具白名单与失败回注、结构化 Trace、checkpoint/resume、验收条件判定、回归集与 CI 门禁、三值权限与审批、超时熔断等。

## 关联

- 概念：[tool-calling-cycle.md](https://tool-calling-cycle.md/)
- 概念：[loop-as-state-machine.md](https://loop-as-state-machine.md/)
- Lab：[lab02-min-harness](https://../02-labs/lab02-min-harness/README.md)
- 后续：阶段四 `four-layer-architecture.md`、阶段五 `three-valued-permission.md`