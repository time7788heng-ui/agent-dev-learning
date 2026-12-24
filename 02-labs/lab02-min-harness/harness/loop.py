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