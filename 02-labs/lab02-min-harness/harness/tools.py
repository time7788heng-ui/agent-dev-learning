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