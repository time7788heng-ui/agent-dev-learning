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



#追加 OpenAI 兼容适配器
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