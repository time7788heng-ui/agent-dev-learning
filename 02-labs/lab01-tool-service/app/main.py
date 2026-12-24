#Python 标准库 pathlib里的 Path 类

from pathlib import Path

from fastapi import FastAPI, HTTPException

from app.schemas import (
    ReadFileRequest,
    ReadFileResponse,
    WriteFileRequest,
    WriteFileResponse,
)
##必须是规范化的绝对路径
WORKSPACE = (Path(__file__).resolve().parent.parent / "workspace").resolve()
WORKSPACE.mkdir(exist_ok=True)

app = FastAPI(title="Lab01 Tool Service")


def safe_path(rel: str) -> Path:
    base = WORKSPACE
    p = (base / rel).resolve()
    if p != base and base not in p.parents:
        raise HTTPException(status_code=400, detail="path escapes workspace")
    return p


@app.post("/tools/read_file", response_model=ReadFileResponse)
async def read_file(req: ReadFileRequest):
    p = safe_path(req.path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="file not found")
    return ReadFileResponse(path=req.path, content=p.read_text(encoding="utf-8"))


@app.post("/tools/write_file", response_model=WriteFileResponse)
async def write_file(req: WriteFileRequest):
    p = safe_path(req.path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(req.content, encoding="utf-8")
    return WriteFileResponse(
        path=req.path,
        bytes_written=len(req.content.encode("utf-8")),
    )
