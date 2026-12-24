# Lab02 最小 Agent Harness

## 目标

不依赖 LangChain 等框架，手写一个能完成简单任务的最小 Agent Harness，覆盖：

- 显式状态机 Agent Loop
- 工具白名单 + Pydantic Schema 校验 + workspace 路径边界
- 工具失败作为 observation 回注，不中断 Loop
- 结构化 Trace（JSONL）
- checkpoint / resume，且恢复时不重复执行已完成副作用
- 确定性验收条件，不信模型自述“完成了”

演示任务：读取 `workspace\README.md`，找到第一个标题，写入 `workspace\output.txt`。

## 目录结构

```text
lab02-min-harness\
├── README.md
├── NOTES.md
├── requirements.txt
├── run.py
├── harness\
│   ├── __init__.py
│   ├── state.py          # 显式状态枚举与终态集合
│   ├── trace.py          # 结构化 Trace 记录器（JSONL）
│   ├── tools.py          # 工具白名单、Pydantic 校验、路径边界、错误回注
│   ├── acceptance.py     # 确定性验收条件
│   ├── checkpoint.py     # checkpoint 保存/加载
│   ├── llm.py            # MockLLM 与 OpenAI 兼容适配器
│   └── loop.py           # 状态机主循环 + 幂等恢复
├── workspace\
│   ├── README.md         # 测试任务文件
│   └── .gitkeep
├── traces\
│   └── .gitkeep          # 运行生成 run.jsonl，已 gitignore
└── checkpoints\
    └── .gitkeep          # 运行生成 latest.json，已 gitignore
```

## 每个文件的作用

| 文件                    | 作用                                                         |
| ----------------------- | ------------------------------------------------------------ |
| `run.py`                | 入口：解析 `--reset / --resume / --stop-after-tools / --live`，选择 Mock 或真实模型，启动 Loop |
| `harness\state.py`      | 定义 `INIT / PLANNING / EXECUTING_TOOL / OBSERVING / COMPLETED / FAILED` 状态与终态集合 |
| `harness\trace.py`      | 每次事件追加一行 JSON 到 `traces\run.jsonl`，包含 `step_id / state / event_type` 等 |
| `harness\tools.py`      | 白名单、Pydantic 校验、`safe_path()`、执行工具；失败返回 `is_error=True` 的结构化结果 |
| `harness\acceptance.py` | 代码判断 `output.txt` 是否存在、非空、以 `#` 开头且等于 README 第一个标题 |
| `harness\checkpoint.py` | 原子写入/读取 checkpoint JSON                                |
| `harness\llm.py`        | `MockLLM` 用于离线验证 Loop；`OpenAICompatibleLLM` 用于真实模型 |
| `harness\loop.py`       | 状态机流转、工具执行、Trace、checkpoint、幂等去重、模拟中断  |
| `workspace\README.md`   | 被读取的任务输入文件                                         |
| `workspace\output.txt`  | 任务产物，运行时生成，不提交                                 |

## 调用关系

```mermaid
flowchart TD
    A[run.py] --> B[HarnessLoop]
    B --> C[State: PLANNING]
    C --> D[LLM.generate]
    D -->|has tool_calls| E[State: EXECUTING_TOOL]
    D -->|no tool_calls| F[State: OBSERVING]
    E --> G[execute_tool: 白名单 + Schema + safe_path]
    G --> H[追加 tool 消息]
    H --> I[save_checkpoint + Trace]
    I --> F
    F --> J[check_acceptance]
    J -->|通过| K[COMPLETED]
    J -->|不通过且未超轮次| C
    J -->|达到 max_turns| L[FAILED]
```

## 核心状态流转

```text
INIT -> PLANNING
PLANNING:
  有 tool_calls -> EXECUTING_TOOL
  无 tool_calls -> OBSERVING
EXECUTING_TOOL:
  执行工具 -> 回注 tool 消息 -> OBSERVING
OBSERVING:
  验收通过 -> COMPLETED
  验收失败且 turns < max_turns -> PLANNING
  达到 max_turns -> FAILED
```

终止条件 = **最大轮次 + 模型无工具调用触发验收 + 验收条件通过**，三者联合。

## 环境与依赖

Windows PowerShell：

```powershell
cd 02-labs\lab02-min-harness
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt`：

```txt
pydantic>=2.6
# 真实模型模式按需：
# openai>=1.0
```

## 运行方式

### 1. 离线 Mock 模式（推荐先跑）

```powershell
.\.venv\Scripts\python.exe run.py --reset
```

预期输出：

```text
final_state=COMPLETED
trace=...\traces\run.jsonl
checkpoint=...\checkpoints\latest.json
```

查看产物：

```powershell
Get-Content .\workspace\output.txt
```

应得到 README 的第一个标题，例如：

```text
# Agent Harness Lab02
```

查看 Trace：

```powershell
Get-Content .\traces\run.jsonl
```

重点观察事件：

- `agent_start`
- `turn_start`
- `model_response`
- `tool_execution_start` / `tool_execution_end`（含 `args_source`、`policy_decision`）
- `acceptance_check`
- `agent_end`

### 2. 验证模拟中断与恢复

第一次：执行 1 次工具后中断

```powershell
.\.venv\Scripts\python.exe run.py --reset --stop-after-tools 1
```

预期：

```text
final_state=EXECUTING_TOOL
```

第二次：从 checkpoint 恢复

```powershell
.\.venv\Scripts\python.exe run.py --resume
```

预期：

```text
final_state=COMPLETED
```

重点确认 Trace 中出现：

- `checkpoint_resumed`
- `tool_skipped_idempotent`（已执行的 `read_file` 不重复执行）
- `acceptance_check passed=True`

再测写完文件后中断：

```powershell
.\.venv\Scripts\python.exe run.py --reset --stop-after-tools 2
.\.venv\Scripts\python.exe run.py --resume
```

确认 `write_file` 不会重复执行，直接验收完成。

### 3. 工具边界与失败回注自检

```powershell
.\.venv\Scripts\python.exe -c "from harness.tools import execute_tool; print(execute_tool('read_file', {'path':'README.md'}, step_id=1, call_id='c1'))"
.\.venv\Scripts\python.exe -c "from harness.tools import execute_tool; print(execute_tool('read_file', {'path':'../app/main.py'}, step_id=1, call_id='c2'))"
.\.venv\Scripts\python.exe -c "from harness.tools import execute_tool; print(execute_tool('delete_all', {}, step_id=1, call_id='c3'))"
```

预期：

- 第一次 `ok=True`
- 第二次 `is_error=True, error=path_escapes_workspace`
- 第三次 `is_error=True, error=tool_not_allowed`

### 4. 确定性验收自检

```powershell
Remove-Item .\workspace\output.txt -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -c "from harness.acceptance import check_acceptance; print(check_acceptance('demo'))"
.\.venv\Scripts\python.exe -c "from pathlib import Path; Path('workspace/output.txt').write_text('# Agent Harness Lab02', encoding='utf-8')"
.\.venv\Scripts\python.exe -c "from harness.acceptance import check_acceptance; print(check_acceptance('demo'))"
```

预期第一次 `False`，第二次 `True`。

### 5. 接真实模型（可选）

安装 `openai` 后设置环境变量：

```powershell
.\.venv\Scripts\python.exe -m pip install openai
$env:LLM_BASE_URL="https://api.deepseek.com/v1"   # 或本地 Ollama: http://127.0.0.1:11434/v1
$env:LLM_MODEL="deepseek-chat"
$env:LLM_API_KEY="你的key"
.\.venv\Scripts\python.exe run.py --reset --live
```

真实模型行为具有非确定性，Trace 中会看到不同的工具选择或参数；如果失败，先看 Trace 定位是哪一步偏离预期。

## Trace 示例

```json
{"timestamp":"2026-12-24T10:00:00+00:00","event_type":"tool_execution_start","step_id":3,"state":"EXECUTING_TOOL","call_id":"call_mock_read_1","tool_name":"read_file","args":{"path":"README.md"},"args_source":"model_generated","policy_decision":"allowed"}
{"timestamp":"2026-12-24T10:00:00+00:00","event_type":"tool_execution_end","step_id":4,"state":"EXECUTING_TOOL","call_id":"call_mock_read_1","tool_name":"read_file","is_error":false,"error":null,"side_effect_id":null,"result_summary":"ok=True error=None"}
```

## 当前限制

- 工具按顺序执行，还没有并行只读工具调度。
- Trace 是扁平事件列表 + `step_id` 关联，尚未做成 Pi 式嵌套生命周期事件流。
- checkpoint 是线性快照，不支持从任意历史节点分叉回放。
- 没有上下文窗口计数、截断和 Compaction。
- 没有三值权限（allow / deny / ask）和 `WAITING_APPROVAL` 状态。
- 没有超时、重试、资源限制和完整沙箱；Docker 隔离只在 Lab01 验证过。
- 验收条件只针对当前固定任务写死，尚未抽象为可配置规则。

## 关联

- 概念：[what-is-harness](../../01-concepts/02-agent-loop/what-is-harness.md)
- 概念：[tool-calling-cycle](../../01-concepts/02-agent-loop/tool-calling-cycle.md)
- 概念：[loop-as-state-machine](../../01-concepts/02-agent-loop/loop-as-state-machine.md)
- 概念：[short-vs-persistent-state](../../01-concepts/02-agent-loop/short-vs-persistent-state.md)
- 概念：[trace-vs-log](../../01-concepts/02-agent-loop/trace-vs-log.md)
- 概念：[acceptance-criteria](../../01-concepts/02-agent-loop/acceptance-criteria.md)
- 设计笔记：[NOTES.md](NOTES.md)
- 前置 Lab：[lab01-tool-service](../lab01-tool-service/README.md)