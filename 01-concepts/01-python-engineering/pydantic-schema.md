---
stage: 01
status: draft
tags: [pydantic, schema, validation, tool]
updated: 2026-12-22
related_lab: ../../02-labs/lab01-tool-service/
---

# Pydantic Schema

## 一句话定义

Pydantic 用 Python 类型声明定义数据结构和校验规则，在工具真正执行前拦住缺字段、类型错误、格式不对等“模型幻觉参数”。

## 为什么需要它

模型生成工具参数不是确定性的。它可能：

- 少传必填字段，例如只给 `content` 不给 `path`
- 把数字传成字符串
- 编造一个不存在的字段名
- 传入 `../app/main.py` 这类越界路径

如果没有 Schema 校验，这些参数会直接进入你的文件系统、数据库或命令执行逻辑。**Schema 是 Agent 工具层的第一道防线，但它只管“参数形状”，不管“业务是否安全”。**

## 在计划中的位置

- 阶段一：Lab01 用 Pydantic 定义工具输入输出，FastAPI 自动把校验失败转成 422
- 阶段二：手写 Harness 时，每个工具都要有 Schema 校验
- 阶段五：三值权限判定会在 Schema 校验之后，继续做业务边界和危险操作判断

对应 Lab：[lab01-tool-service](../../02-labs/lab01-tool-service/README.md)

## 最小例子

```python
from pydantic import BaseModel, Field


class ReadFileRequest(BaseModel):
    path: str = Field(..., description="相对于 workspace 的文件路径")
```

- `path: str`：要求必须是字符串
- `Field(...)`：表示必填
- `description`：会出现在 FastAPI `/docs` 里，也方便后续生成工具描述给模型看

当请求缺少 `path` 或类型不对时，Pydantic 会抛出 `ValidationError`，FastAPI 自动返回 HTTP 422，例如：

```json
{
  "detail": [
    {
      "type": "missing",
      "loc": ["body", "path"],
      "msg": "Field required"
    }
  ]
}
```

但要注意：**Pydantic 校验通过不代表安全**。`path = "../app/main.py"` 是合法字符串，Schema 不会拦它，所以 Lab01 里还要有 `safe_path()` 做 workspace 边界检查，越界返回 400。

## 常见误解

- **误解 1：给了 Schema，模型就一定会按 Schema 传参。**
  不会。Schema 只是你的校验层，模型仍可能传错，必须靠运行时校验兜底。
- **误解 2：Pydantic 校验过了就安全了。**
  类型正确不等于业务安全。路径越界、重复操作、越权访问都需要额外策略。
- **误解 3：422 和 400 是一回事。**
  在 Lab01 里：422 表示请求体不符合 Schema（缺字段、类型错）；400 表示格式正确但业务规则不允许（例如路径逃出 workspace）。
- **误解 4：工具描述和参数 Schema 是两套东西。**
  实际工程里通常从同一份 Schema 生成给模型看的工具定义，减少不一致。

## 自检问题

1. 如果模型传了 `{"path": 123}`，会在哪一层被拦住？返回什么状态码？
2. 如果模型传了 `{"path": "../app/main.py"}`，为什么 Pydantic 不会拦？Lab01 里谁拦了它？
3. 为什么说 Schema 校验和权限/边界检查是两层不同的防线？
4. `Field(..., description=...)` 里的 description 对 Agent 有什么实际用途？

## 关联

- 概念：[messages-and-tokens.md](https://messages-and-tokens.md/)
- Lab：[lab01-tool-service](https://../02-labs/lab01-tool-service/README.md)
- 后续：阶段五 `three-valued-permission.md`