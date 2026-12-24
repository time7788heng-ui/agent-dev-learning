---
stage: 01
status: draft
tags: [pydantic, schema, validation, tool]
updated: 2026-12-22
related_lab: ../../02-labs/lab01-tool-service/
---

# Pydantic Schema

## 一句话定义

Pydantic (py-data-validate)用 Python 类型声明定义数据结构和校验规则，在工具真正执行前拦住缺字段、类型错误、格式不对等“模型幻觉参数”。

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



## 三个核心对象

#### `BaseModel`

 pydantic 库里面的BaseModel，是数据的“模板”，所有你自己定义的数据实体类都要继承它。

```py
from pydantic import BaseModel

class ReadFileRequest(BaseModel):
    path: str
```

以上几行就得到了：

| 能力                 | 怎么用                                           |
| -------------------- | ------------------------------------------------ |
| 实例化 + 校验        | `ReadFileRequest(path="a.txt")`                  |
| 缺字段就报错         | `ReadFileRequest()` → `ValidationError`          |
| 类型不对就报错       | `ReadFileRequest(path=None)` → `ValidationError` |
| 转回 dict            | `.model_dump()`                                  |
| 转成 JSON            | `.model_dump_json()`                             |
| 从 dict 校验         | `ReadFileRequest.model_validate({...})`          |
| 从 JSON 校验         | `ReadFileRequest.model_validate_json("{...}")`   |
| **导出 JSON Schema** | `.model_json_schema()` ← Agent 用的就是它        |
| 属性访问             | `req.path`                                       |

**`BaseModel` 就是 "会自我校验的 dataclass"。** 你只需要声明字段，剩下的方法它全给你。

#### `Field`

`Field` 的完整职责是**给一个字段挂约束和元信息**。

```py
from pydantic import BaseModel, Field

class ReadFileRequest(BaseModel):
    path: str = Field(
        ...,                                    # ① 默认值位置：... 表示必填
        description="相对于 workspace 的文件路径",  # ② 写进 Schema，给模型/文档看
        min_length=1,                           # ③ 最短 1 个字符
        max_length=260,                         # ④ 最长 260（Windows 路径上限附近）
    )
```

常见约束：

| 参数                        | 作用               | 例子                          |
| --------------------------- | ------------------ | ----------------------------- |
| `min_length` / `max_length` | 字符串长度         | `min_length=1`                |
| `ge` / `gt` / `le` / `lt`   | 数值范围           | `Field(8192, ge=1, le=65536)` |
| `pattern`                   | 正则               | `pattern=r"^[\w./-]+$"`       |
| `description`               | 写进 Schema 的说明 | 给模型看的语义提示            |
| `examples`                  | 示例值             | 帮助模型理解格式              |
| `alias`                     | 别名               | 兼容外部字段名                |

**`description` 的三个去处**：

- FastAPI 的 `/docs` 页面（给人看）
- **`model_json_schema()` 的输出**（给**模型**看）← **对 Agent 最关键**
- 报错信息里（`loc` 能定位到字段）

#### `ValidationError`

错误的“结构化形态”

```py
from pydantic import ValidationError

try:
    ReadFileRequest()
except ValidationError as e:
    print(e)
```

输出：

```plaintext
1 validation error for ReadFileRequest
path
  Field required [type=missing, input_value={}, input_type=dict]
```

`e.errors()` 给你**机器可读**的列表：

```plaintext
[
  {
    "type": "missing",//错误类型
    "loc": ("path",),//哪个字段
    "msg": "Field required",//人话
    "input": {},//传了什么
  }
]
```

## 最小例子

```python
from pydantic import BaseModel, Field
class ReadFileRequest(BaseModel):
    path: str = Field(..., description="相对于 workspace 的文件路径")
```

- `path: str`：要求必须是字符串
- `Field(...)`：表示必填
- `description`：会出现在 FastAPI `/docs` 里，也方便后续生成工具描述给模型看

使用：

```py
# 构造这个请求对象
req = ReadFileRequest(path="/test/demo.txt")
# 自动转字典
print(req.model_dump())
# 输出 {'path': '/test/demo.txt'}
# 如果不传path，或者传path=123，pydantic直接抛出校验错误
```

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
- Pydantic 会**自动类型转换**：**Pydantic 的默认模式是 "宽松（lax）" 而不是 "严格（strict）"**—— 它不只是 "检查"，还会**尝试转换**。

  - ```py
    class Foo(BaseModel):
        n: int
        flag: bool
    
    Foo(n="123", flag="true")   # ✅ 成功！n 变成 123（int），flag 变成 True（bool）
    Foo(n="abc", flag=True)     # ❌ ValidationError: int_parsing
    ```

- Pydantic v2 移除了 `int → str` 的隐式转换。你的 `path: str` 如果收到数字 `123`，**会报 422，而不是变成 `"123"`**。这是 v1 教程里会误导你的地方。

- **为什么默认宽松？** 因为现实数据源（JSON、表单、环境变量）里数字经常是字符串。宽松模式减少无意义的报错。但**对 Agent 场景，宽松可能有害**—— 模型传了个 `"path": 123`，你希望它立刻知道错了、而不是被悄悄转成 `"123"` 然后读了个奇怪的文件。

## 自检问题

- 如果模型传了 `{"path": 123}`，会在哪一层被拦住？返回什么状态码？

  - 拦住的位置：Pydantic 校验层。`read_file` 函数体一行都没执行。

  - ```plaintext
    ① 请求体 {"path": 123} 到达
            ↓
    ② FastAPI 看到 read_file(req: ReadFileRequest)，调 ReadFileRequest.model_validate(body)
            ↓
    ③ Pydantic 检查 path 声明为 str，收到 123（int）
            ↓
    ④ 抛 ValidationError，错误类型 string_type
            ↓
    ⑤ FastAPI 的 RequestValidationError 处理器把异常转成 HTTP 响应
            ↓
    ⑥ 返回 422，此时你的业务代码完全没被调用
    ```

- 如果模型传了 `{"path": "../app/main.py"}`，为什么 Pydantic 不会拦？Lab01 里谁拦了它？

  - `"../app/main.py"` 是合法字符串，Schema 只能判断值自身属性、没有环境上下文，所以拦不住；由 `safe_path()` 用 `resolve()` 归一化后用 `base in p.parents` 做层级判定，返回 400。

  - ```py
    def safe_path(rel: str) -> Path:
        base = WORKSPACE
        p = (base / rel).resolve()#拼接完，消掉 `..`、转绝对路径
        if p != base and base not in p.parents:#workspace 不是 app/main.py 的祖先
            raise HTTPException(status_code=400, detail="path escapes workspace")
        return p
    ```

- 为什么说 Schema 校验和权限/边界检查是两层不同的防线？

  - 两层解决正交问题：Schema 判 "格式对不对"、无上下文、失败可自愈，回 422；业务层判 "该不该做"、依赖运行时上下文、失败需授权，回 400。合法不等于安全 —— 所有安全漏洞的输入几乎都是格式合法的，所以两层不可合并、顺序不可颠倒。

- `Field(..., description=...)` 里的 description 对 Agent 有什么实际用途？

  - `description` 不是文档而是 prompt，通过 `model_json_schema()` 进入 tools 定义，是模型了解工具的唯一通道。字段级描述降低参数错误率、传递副作用与后续动作这类约束系统表达不了的信息；函数级描述决定模型什么时候选它、什么时候别选。它占用每轮重复计费的 token，所以要精炼且每句都改变行为。

## 关联

- 概念：[messages-and-tokens.md](https://messages-and-tokens.md/)
- Lab：[lab01-tool-service](https://../02-labs/lab01-tool-service/README.md)
- 后续：阶段五 `three-valued-permission.md`