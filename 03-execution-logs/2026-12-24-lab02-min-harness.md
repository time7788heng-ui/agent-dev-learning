# 2026-12-24 Lab02 主题

## 本次目标

1. 给定任务“读取 README.md，找到第一个标题，写入 output.txt”，Harness 自动循环完成。
2. Trace 用 JSONL 记录每一步的 `step_id / state / tool_name / args_source / policy_decision`。
3. 用 `--stop-after-tools` 模拟进程中断，再 `--resume` 从 checkpoint 继续，且**不重复执行已完成的副作用**。
4. 验收条件由代码确定性判定，不依赖模型说“完成了”。

## 执行步骤

### 创建目录、虚拟环境、依赖和测试 README

```bash
cd D:\A\github_project\agent-dev-learning

New-Item -ItemType Directory -Force -Path `
  02-labs\lab02-min-harness\harness, `
  02-labs\lab02-min-harness\workspace, `
  02-labs\lab02-min-harness\traces, `
  02-labs\lab02-min-harness\checkpoints

New-Item -ItemType File -Force -Path 02-labs\lab02-min-harness\harness\__init__.py
New-Item -ItemType File -Force -Path 02-labs\lab02-min-harness\workspace\.gitkeep
New-Item -ItemType File -Force -Path 02-labs\lab02-min-harness\traces\.gitkeep
New-Item -ItemType File -Force -Path 02-labs\lab02-min-harness\checkpoints\.gitkeep
```

创建 `02-labs\lab02-min-harness\requirements.txt`：

```
pydantic>=2.6
# 真实模型模式需要时再安装：
# openai>=1.0
```

创建 `02-labs\lab02-min-harness\workspace\README.md`：

```md
# Agent Harness Lab02

这是 Lab02 的测试项目说明。

## 目标
读取本文件的第一个标题，写入 output.txt。
```

进入目录并建虚拟环境：

```powershell
cd 02-labs\lab02-min-harness
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

>python -m venv .venv
>
>在当前文件夹，创建一个名叫 `.venv` 的 Python 虚拟环境
>
>.\.venv\Scripts\python.exe -m pip install -r requirements.txt
>
>读取 requirements.txt 文件，把里面写的所有依赖包全部依次安装

> [!CAUTION]
>
> 执行.\.venv\Scripts\python.exe -m pip install -r requirements.txt 时报错
>
> ```
> UnicodeDecodeError: 'gbk' codec can't decode byte 0x80
> ```
>
> Windows 下 pip 读取 `requirements.txt` 默认用系统编码 **GBK**，但你的文件实际是 **UTF-8（带中文 / 特殊字符）**，GBK 解不开，直接炸了。
>
> 解决办法：把 requirements.txt 里面中文删除。

**完成标志**：目录树齐全，`.venv` 里能 import `pydantic`。

### 写 `state.py` 和 `trace.py`

`harness\state.py`

```py
from enum import Enum


class State(str, Enum):
    INIT = "INIT"
    PLANNING = "PLANNING"
    EXECUTING_TOOL = "EXECUTING_TOOL"
    OBSERVING = "OBSERVING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


TERMINAL_STATES = {State.COMPLETED, State.FAILED}
```

`harness\trace.py`

```python
import json
from datetime import datetime, timezone
from pathlib import Path


class TraceRecorder:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event_type: str, *, step_id: int, state: str, **fields):
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "step_id": step_id,
            "state": state,
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record
```

自检

在 `lab02-min-harness` 目录执行：

```powershell
.\.venv\Scripts\python.exe -c "from harness.state import State; from harness.trace import TraceRecorder; print(State.PLANNING.value)"
```

再测 Trace 写一行：

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from harness.trace import TraceRecorder; t=TraceRecorder(Path('traces/test.jsonl')); t.emit('agent_start', step_id=1, state='INIT', task='demo'); print('ok')"
Get-Content .\traces\test.jsonl
```

**完成标志**：`traces\test.jsonl` 有一行结构化 JSON，包含 `event_type / step_id / state`。



### 写 `tools.py`（白名单 + Pydantic + 路径边界 + 错误回注）

### `harness\tools.py`

```python
import json
from pathlib import Path
from pydantic import BaseModel, Field, ValidationError

WORKSPACE = (Path(__file__).resolve().parent.parent / "workspace").resolve()
WORKSPACE.mkdir(parents=True, exist_ok=True)


class ReadFileRequest(BaseModel):
    path: str = Field(..., description="相对 workspace 的文件路径")


class WriteFileRequest(BaseModel):
    path: str = Field(..., description="相对 workspace 的文件路径")
    content: str = Field(..., description="要写入的文本内容")


ALLOWED_TOOLS = {
    "read_file": ReadFileRequest,
    "write_file": WriteFileRequest,
}

TOOL_DESCRIPTIONS = [
    {
        "name": "read_file",
        "description": "读取 workspace 内的文本文件",
        "parameters": {"path": "string"},
    },
    {
        "name": "write_file",
        "description": "写入 workspace 内的文本文件",
        "parameters": {"path": "string", "content": "string"},
    },
]


def safe_path(rel: str) -> Path:
    base = WORKSPACE
    p = (base / rel).resolve()
    if p != base and base not in p.parents:
        raise ValueError("path_escapes_workspace")
    return p


def execute_tool(name: str, args: dict, *, step_id: int, call_id: str) -> dict:
    if name not in ALLOWED_TOOLS:
        return {
            "ok": False,
            "is_error": True,
            "error": "tool_not_allowed",
            "detail": name,
        }

    model_cls = ALLOWED_TOOLS[name]
    try:
        req = model_cls.model_validate(args)
    except ValidationError as e:
        return {
            "ok": False,
            "is_error": True,
            "error": "validation_error",
            "detail": e.errors(),
        }

    try:
        if name == "read_file":
            p = safe_path(req.path)
            if not p.exists():
                return {
                    "ok": False,
                    "is_error": True,
                    "error": "file_not_found",
                    "detail": req.path,
                }
            content = p.read_text(encoding="utf-8")
            return {
                "ok": True,
                "is_error": False,
                "path": req.path,
                "content": content,
            }

        if name == "write_file":
            p = safe_path(req.path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(req.content, encoding="utf-8")
            return {
                "ok": True,
                "is_error": False,
                "path": req.path,
                "bytes_written": len(req.content.encode("utf-8")),
                "side_effect_id": f"se:{step_id}:{call_id}",
            }
    except ValueError as e:
        return {"ok": False, "is_error": True, "error": str(e)}

    return {"ok": False, "is_error": True, "error": "unknown_tool_path"}


def tool_result_to_message(call_id: str, name: str, result: dict) -> dict:
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "name": name,
        "content": json.dumps(result, ensure_ascii=False),
    }
```

自检三种情况

```powershell
.\.venv\Scripts\python.exe -c "from harness.tools import execute_tool; print(execute_tool('read_file', {'path':'README.md'}, step_id=1, call_id='c1'))"
```

```powershell
.\.venv\Scripts\python.exe -c "from harness.tools import execute_tool; print(execute_tool('read_file', {'path':'../app/main.py'}, step_id=1, call_id='c2'))"
```

```powershell
.\.venv\Scripts\python.exe -c "from harness.tools import execute_tool; print(execute_tool('delete_all', {}, step_id=1, call_id='c3'))"
```



预期：

- 第一次 `ok=True`，能读到 `README.md`
- 第二次 `ok=False, error=path_escapes_workspace`
- 第三次 `ok=False, error=tool_not_allowed`

![image-20261224135848720](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224135848720.png)

**完成标志**：三种情况都返回结构化 dict，而不是抛异常中断。

### 写 `acceptance.py`

`harness\acceptance.py`

```python
from pathlib import Path
from typing import Optional, Tuple

WORKSPACE = (Path(__file__).resolve().parent.parent / "workspace").resolve()


def _first_heading(readme_path: Path) -> Optional[str]:
    if not readme_path.exists():
        return None
    for line in readme_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("#"):
            return s
    return None


def check_acceptance(task: str) -> Tuple[bool, str]:
    readme = WORKSPACE / "README.md"
    output = WORKSPACE / "output.txt"

    expected = _first_heading(readme)
    if expected is None:
        return False, "README.md 中未找到标题"

    if not output.exists():
        return False, "output.txt 不存在"

    actual = output.read_text(encoding="utf-8").strip()
    if not actual:
        return False, "output.txt 为空"

    if not actual.startswith("#"):
        return False, "output.txt 不以标题开头"

    if actual != expected:
        return False, f"标题不匹配: expected={expected!r}, actual={actual!r}"

    return True, "验收通过：output.txt 与 README 第一个标题一致"
```

自检

先删掉可能存在的 output.txt，再测失败和成功：

```powershell
Remove-Item .\workspace\output.txt -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -c "from harness.acceptance import check_acceptance; print(check_acceptance('demo'))"
Set-Content -Encoding utf8 .\workspace\output.txt "# Agent Harness Lab02"
.\.venv\Scripts\python.exe -c "from harness.acceptance import check_acceptance; print(check_acceptance('demo'))"
```

预期第一次返回 `(False, 'output.txt 不存在')`，第二次返回 `(True, '验收通过...')`。

![image-20261224140616697](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224140616697.png)

**完成标志**：验收是确定性代码判断，不依赖任何模型输出。

>上述结果出问题，打开VS，output.txt里面是有内容的# Agent Harness Lab02。但是输出是false
>
>**原因**：Windows PowerShell 5.1 的 `Set-Content -Encoding utf8` 会在文件开头写入 UTF-8 BOM（不可见字符 `\ufeff`）。
>
>所以文件看起来是：
>
>```
># Agent Harness Lab02
>```
>
>但 Python 用 `encoding="utf-8"` 读出来实际是：
>
>```
>\ufeff# Agent Harness Lab02
>```
>
>`"\ufeff# ...".startswith("#")` 返回 `False`，于是 `check_acceptance` 报“output.txt 不以标题开头”。
>
>**解决**：打开 `harness\acceptance.py`，把所有 `read_text(encoding="utf-8")` 改成 `encoding="utf-8-sig"`。`utf-8-sig` 会在读取时自动去掉 BOM，有 BOM 和无 BOM 都能正常读。
>
>**结果**：
>
>![image-20261224141004488](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224141004488.png)

### 写 `checkpoint.py`

`harness\checkpoint.py`

```python
import json
from pathlib import Path
from typing import Any


def save_checkpoint(path: Path, data: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_checkpoint(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
```

自检

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from harness.checkpoint import save_checkpoint, load_checkpoint; p=Path('checkpoints/test.json'); save_checkpoint(p, {'state':'INIT','messages':[]}); print(load_checkpoint(p))"
```

**完成标志**：能写能读 JSON checkpoint。

![image-20261224141230952](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224141230952.png)

### 写 `llm.py`（先用 MockLLM，再接真实模型接口）

`harness\llm.py`

```python
import json


def _first_heading_from_messages(messages: list[dict]):
    for m in reversed(messages):
        if m.get("role") == "tool" and m.get("name") == "read_file":
            try:
                data = json.loads(m.get("content", "{}"))
            except json.JSONDecodeError:
                continue
            if data.get("ok"):
                for line in data.get("content", "").splitlines():
                    s = line.strip()
                    if s.startswith("#"):
                        return s
    return None


def _already_called(messages: list[dict], tool_name: str) -> bool:
    for m in messages:
        if m.get("role") == "assistant":
            for tc in m.get("tool_calls", []) or []:
                if tc.get("name") == tool_name:
                    return True
    return False


class MockLLM:
    """
    离线确定性模型：只用于验证状态机 Loop、Trace、checkpoint、验收。
    不依赖网络和 API Key。
    """

    def generate(self, messages: list[dict], tool_descriptions: list[dict]) -> dict:
        # 1) 还没读文件 -> 调 read_file
        if not _already_called(messages, "read_file"):
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_mock_read_1",
                        "name": "read_file",
                        "arguments": {"path": "README.md"},
                    }
                ],
            }

        # 2) 读到标题但还没写 -> 调 write_file
        heading = _first_heading_from_messages(messages)
        if heading and not _already_called(messages, "write_file"):
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_mock_write_1",
                        "name": "write_file",
                        "arguments": {
                            "path": "output.txt",
                            "content": heading,
                        },
                    }
                ],
            }

        # 3) 不再调用工具，交给 OBSERVING 验收
        return {
            "role": "assistant",
            "content": "任务已完成，等待验收。",
            "tool_calls": [],
        }
```

自检

```powershell
.\.venv\Scripts\python.exe -c "from harness.llm import MockLLM; print(MockLLM().generate([{'role':'user','content':'demo'}], []))"
```

预期返回带 `read_file` 的 tool_calls。

**完成标志**：MockLLM 能根据 messages 历史决定 read → write → done。

![image-20261224141343785](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224141343785.png)

### 写 `loop.py`（状态机 + Trace + checkpoint + 幂等恢复）

`harness\loop.py`

```python
from pathlib import Path
from typing import Any

from .acceptance import check_acceptance
from .checkpoint import load_checkpoint, save_checkpoint
from .state import State, TERMINAL_STATES
from .tools import (
    ALLOWED_TOOLS,
    TOOL_DESCRIPTIONS,
    execute_tool,
    tool_result_to_message,
)
from .trace import TraceRecorder


class HarnessLoop:
    def __init__(
        self,
        llm,
        *,
        task: str,
        trace_path: Path,
        checkpoint_path: Path,
        max_turns: int = 6,
        stop_after_tools: int | None = None,
    ):
        self.llm = llm
        self.task = task
        self.trace = TraceRecorder(trace_path)
        self.checkpoint_path = Path(checkpoint_path)
        self.max_turns = max_turns
        self.stop_after_tools = stop_after_tools

        self.state = State.INIT
        self.turns = 0
        self.step_id = 0
        self.messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": "你是文件任务助手，只允许调用白名单工具，路径必须在 workspace 内。",
            },
            {"role": "user", "content": task},
        ]
        self.processed_tool_call_ids: list[str] = []
        self.side_effect_ids: list[str] = []
        self.tool_executions_count = 0
        self.interrupted = False

    def _emit(self, event_type: str, **fields):
        self.step_id += 1
        self.trace.emit(
            event_type,
            step_id=self.step_id,
            state=self.state.value,
            **fields,
        )

    def _save_checkpoint(self):
        data = {
            "task": self.task,
            "state": self.state.value,
            "turns": self.turns,
            "step_id": self.step_id,
            "messages": self.messages,
            "processed_tool_call_ids": self.processed_tool_call_ids,
            "side_effect_ids": self.side_effect_ids,
            "tool_executions_count": self.tool_executions_count,
        }
        save_checkpoint(self.checkpoint_path, data)

    @classmethod
    def resume(
        cls,
        llm,
        *,
        trace_path: Path,
        checkpoint_path: Path,
        max_turns: int = 6,
        stop_after_tools: int | None = None,
    ):
        data = load_checkpoint(checkpoint_path)
        obj = cls(
            llm,
            task=data["task"],
            trace_path=trace_path,
            checkpoint_path=checkpoint_path,
            max_turns=max_turns,
            stop_after_tools=stop_after_tools,
        )
        obj.state = State(data["state"])
        obj.turns = data["turns"]
        obj.step_id = data["step_id"]
        obj.messages = data["messages"]
        obj.processed_tool_call_ids = data.get("processed_tool_call_ids", [])
        obj.side_effect_ids = data.get("side_effect_ids", [])
        obj.tool_executions_count = data.get("tool_executions_count", 0)
        obj._emit(
            "checkpoint_resumed",
            turns=obj.turns,
            messages_count=len(obj.messages),
        )
        return obj

    def run(self) -> State:
        self._emit("agent_start", task=self.task)

        if self.state == State.INIT:
            self.state = State.PLANNING

        while self.state not in TERMINAL_STATES:
            if self.interrupted:
                self._emit("agent_paused", reason="simulated_interrupt")
                return self.state

            if self.state == State.PLANNING:
                self._plan()
            elif self.state == State.EXECUTING_TOOL:
                self._execute_pending_tools()
            elif self.state == State.OBSERVING:
                self._observe()

        self._emit("agent_end", final_state=self.state.value, turns=self.turns)
        return self.state

    def _plan(self):
        self._emit("turn_start", turn=self.turns + 1)

        response = self.llm.generate(self.messages, TOOL_DESCRIPTIONS)
        tool_calls = response.get("tool_calls") or []

        assistant_msg = {
            "role": "assistant",
            "content": response.get("content", ""),
            "tool_calls": tool_calls,
        }
        self.messages.append(assistant_msg)

        self._emit(
            "model_response",
            turn=self.turns + 1,
            has_tool_calls=bool(tool_calls),
            tool_names=[tc.get("name") for tc in tool_calls],
        )
        self._save_checkpoint()

        if tool_calls:
            self.state = State.EXECUTING_TOOL
        else:
            self.state = State.OBSERVING

    def _execute_pending_tools(self):
        last_assistant = None
        for m in reversed(self.messages):
            if m.get("role") == "assistant":
                last_assistant = m
                break

        tool_calls = (last_assistant or {}).get("tool_calls") or []

        for tc in tool_calls:
            call_id = tc.get("id") or f"call_{self.step_id}"
            name = tc.get("name", "")
            args = tc.get("arguments") or {}

            if call_id in self.processed_tool_call_ids:
                self._emit(
                    "tool_skipped_idempotent",
                    call_id=call_id,
                    tool_name=name,
                )
                continue

            self._emit(
                "tool_execution_start",
                call_id=call_id,
                tool_name=name,
                args=args,
                args_source="model_generated",
                policy_decision=(
                    "allowed" if name in ALLOWED_TOOLS else "denied_unknown_tool"
                ),
            )

            result = execute_tool(name, args, step_id=self.step_id, call_id=call_id)

            self._emit(
                "tool_execution_end",
                call_id=call_id,
                tool_name=name,
                is_error=result.get("is_error", False),
                error=result.get("error"),
                side_effect_id=result.get("side_effect_id"),
                result_summary=f"ok={result.get('ok')} error={result.get('error')}",
            )

            self.messages.append(tool_result_to_message(call_id, name, result))
            self.processed_tool_call_ids.append(call_id)

            if result.get("side_effect_id"):
                self.side_effect_ids.append(result["side_effect_id"])

            self.tool_executions_count += 1
            self._save_checkpoint()

            if (
                self.stop_after_tools is not None
                and self.tool_executions_count >= self.stop_after_tools
            ):
                self._emit(
                    "simulated_interrupt",
                    reason="stop_after_tools",
                    count=self.tool_executions_count,
                )
                self.interrupted = True
                return

        self.state = State.OBSERVING
        self._save_checkpoint()

    def _observe(self):
        passed, reason = check_acceptance(self.task)
        self._emit(
            "acceptance_check",
            passed=passed,
            reason=reason,
            turn=self.turns + 1,
        )

        if passed:
            self.state = State.COMPLETED
            self._save_checkpoint()
            return

        if self.turns + 1 >= self.max_turns:
            self.state = State.FAILED
            self._save_checkpoint()
            return

        self.turns += 1
        self.state = State.PLANNING
        self._save_checkpoint()
```



###  写 `run.py` 并跑端到端

`run.py`

```python
import argparse
import sys
from pathlib import Path

from harness.llm import MockLLM
from harness.loop import HarnessLoop
from harness.state import State

BASE_DIR = Path(__file__).resolve().parent
TRACE_PATH = BASE_DIR / "traces" / "run.jsonl"
CHECKPOINT_PATH = BASE_DIR / "checkpoints" / "latest.json"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--task",
        default="读取 README.md，找到第一个标题，写入 output.txt",
    )
    parser.add_argument("--resume", action="store_true", help="从最近 checkpoint 恢复")
    parser.add_argument("--reset", action="store_true", help="清理 trace/checkpoint/output 后重跑")
    parser.add_argument("--max-turns", type=int, default=6)
    parser.add_argument(
        "--stop-after-tools",
        type=int,
        default=None,
        help="模拟中断：执行 N 次工具后暂停",
    )
    args = parser.parse_args()

    if args.reset:
        for p in [
            TRACE_PATH,
            CHECKPOINT_PATH,
            BASE_DIR / "workspace" / "output.txt",
        ]:
            if p.exists():
                p.unlink()

    llm = MockLLM()

    if args.resume:
        if not CHECKPOINT_PATH.exists():
            print("没有可恢复的 checkpoint，请先正常跑一次。")
            sys.exit(1)
        loop = HarnessLoop.resume(
            llm,
            trace_path=TRACE_PATH,
            checkpoint_path=CHECKPOINT_PATH,
            max_turns=args.max_turns,
            stop_after_tools=args.stop_after_tools,
        )
    else:
        loop = HarnessLoop(
            llm,
            task=args.task,
            trace_path=TRACE_PATH,
            checkpoint_path=CHECKPOINT_PATH,
            max_turns=args.max_turns,
            stop_after_tools=args.stop_after_tools,
        )

    state = loop.run()
    final_value = state.value if isinstance(state, State) else str(state)
    print(f"final_state={final_value}")
    print(f"trace={TRACE_PATH}")
    print(f"checkpoint={CHECKPOINT_PATH}")


if __name__ == "__main__":
    main()
```

正常跑一次

```powershell
.\.venv\Scripts\python.exe run.py --reset
```

预期：

```
final_state=COMPLETED
```

查看输出文件：

```powershell
Get-Content .\workspace\output.txt
```

应该是：

```
# Agent Harness Lab02
```

查看 Trace 最后几行：

```powershell
Get-Content .\traces\run.jsonl -Tail 10
```

重点观察：`tool_execution_start / tool_execution_end / acceptance_check / agent_end`。

![image-20261224141830872](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224141830872.png)

### 验证中断与恢复（resume）

**第一次：读到 README 后模拟中断**

```powershell
.\.venv\Scripts\python.exe run.py --reset --stop-after-tools 1
```

预期：

```
final_state=EXECUTING_TOOL
```

此时 checkpoint 已保存，`processed_tool_call_ids` 包含 `call_mock_read_1`，但还没写 output.txt。

![image-20261224142027588](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224142027588.png)

**第二次：从 checkpoint 恢复**

```powershell
.\.venv\Scripts\python.exe run.py --resume
```

预期：

```
final_state=COMPLETED
```

![image-20261224142044991](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224142044991.png)

再查 `output.txt` 和 Trace：

```powershell
Get-Content .\workspace\output.txt
Get-Content .\traces\run.jsonl -Tail 20
```

重点确认：

- Trace 里有 `checkpoint_resumed`
- 有 `tool_skipped_idempotent`（说明不会重复执行已完成的 `read_file`）
- 最终 `acceptance_check passed=True`
- `final_state=COMPLETED`

![image-20261224142109618](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224142109618.png)

![image-20261224142146291](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224142146291.png)

**再测一次“写完文件后中断”**

```powershell
.\.venv\Scripts\python.exe run.py --reset --stop-after-tools 2
.\.venv\Scripts\python.exe run.py --resume
```

预期第二次 resume 后不会重复执行 `write_file`，因为 `processed_tool_call_ids` 里已有 `call_mock_write_1`，直接进入 `OBSERVING` 验收通过。

![image-20261224142230836](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224142230836.png)

------

### （可选但推荐）：接真实 LLM

先在 Mock 模式全部验收通过后再接。安装：

```powershell
.\.venv\Scripts\python.exe -m pip install openai
```

在 `harness\llm.py` 追加 OpenAI 兼容适配器（示例）：

```python
import os
from openai import OpenAI


class OpenAICompatibleLLM:
    def __init__(self):
        self.client = OpenAI(
            api_key=os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY"),
            base_url=os.environ.get("LLM_BASE_URL"),
        )
        self.model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

    def _to_openai_messages(self, messages: list[dict]):
        out = []
        for m in messages:
            if m.get("role") == "assistant" and m.get("tool_calls"):
                out.append(
                    {
                        "role": "assistant",
                        "content": m.get("content") or None,
                        "tool_calls": [
                            {
                                "id": tc["id"],
                                "type": "function",
                                "function": {
                                    "name": tc["name"],
                                    "arguments": json.dumps(
                                        tc.get("arguments") or {},
                                        ensure_ascii=False,
                                    ),
                                },
                            }
                            for tc in m["tool_calls"]
                        ],
                    }
                )
            elif m.get("role") == "tool":
                out.append(
                    {
                        "role": "tool",
                        "tool_call_id": m["tool_call_id"],
                        "content": m.get("content", ""),
                    }
                )
            else:
                out.append({"role": m["role"], "content": m.get("content", "")})
        return out

    def generate(self, messages: list[dict], tool_descriptions: list[dict]) -> dict:
        tools = []
        for t in tool_descriptions:
            props = {k: {"type": "string"} for k in t["parameters"].keys()}
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": {
                            "type": "object",
                            "properties": props,
                            "required": list(t["parameters"].keys()),
                        },
                    },
                }
            )

        resp = self.client.chat.completions.create(
            model=self.model,
            messages=self._to_openai_messages(messages),
            tools=tools,
            tool_choice="auto",
        )
        msg = resp.choices[0].message
        tool_calls = []
        for tc in (msg.tool_calls or []):
            tool_calls.append(
                {
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": json.loads(tc.function.arguments or "{}"),
                }
            )
        return {
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": tool_calls,
        }
```

然后在 `run.py` 里根据 `--live` 选择：

```python
from harness.llm import MockLLM, OpenAICompatibleLLM

parser.add_argument("--live", action="store_true", help="使用真实 OpenAI 兼容模型")
...
llm = OpenAICompatibleLLM() if args.live else MockLLM()
```

设置环境变量（示例，按你用的平台改）：

```powershell
$env:LLM_BASE_URL="https://api.deepseek.com/v1"
$env:LLM_MODEL="deepseek-chat"
$env:LLM_API_KEY="key"
.\.venv\Scripts\python.exe run.py --reset --live
```

![image-20261224143200633](D:\A\study\学习工具\Typora\Typora图片\八股\image-20261224143200633.png)

## 关键输出

## 结论

## 下一步

## 关联

