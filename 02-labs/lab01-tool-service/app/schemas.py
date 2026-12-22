from pydantic import BaseModel, Field


class ReadFileRequest(BaseModel):
    path: str = Field(..., description="相对于 workspace 的文件路径")


class ReadFileResponse(BaseModel):
    path: str
    content: str


class WriteFileRequest(BaseModel):
    path: str = Field(..., description="相对于 workspace 的文件路径")
    content: str = Field(..., description="要写入的文本内容")


class WriteFileResponse(BaseModel):
    path: str
    bytes_written: int