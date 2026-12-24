---
stage: 01
status: draft
tags: [fastapi, web-api, asgi, pydantic, openapi]
updated: 2026-12-23
related_lab: ../../02-labs/lab01-tool-service/
---

# FastAPI

## 一句话定义

FastAPI 是基于 Starlette（网络层）+ Pydantic（校验层）的 Python Web 框架：**用类型标注声明接口契约，框架自动完成请求解析、参数校验、错误响应和 OpenAPI 文档生成。**

## 为什么需要它

Agent 的工具必须是一个"能被网络调用的服务"，而不是一个本地函数。原因有四条：

| 直接 import 调用函数     | 走 HTTP 服务                   |
| :----------------------- | :----------------------------- |
| 模型输出直接触达文件系统 | 中间隔一层网络边界，是物理隔离 |
| 无法独立部署、独立扩容   | 可拆到另一台机器 / 容器        |
| 权限靠代码里的 if        | 网络边界本身是一道门           |
| 没有天然可观测点         | 每个请求都是一个 Trace 单元    |

手写一个 HTTP 服务的成本是这样的（`http.server` 裸写）：

1. 自己判断路径对不对
2. 自己读请求体、自己算 Content-Length
3. 自己解析 JSON、自己处理解析失败
4. 自己检查字段类型（Pydantic 干的活）
5. 写业务
6. 自己拼响应、设 Content-Type、处理编码

**六件事全是样板代码，且还没算上文档、并发、异常兜底。** FastAPI 把 1/2/3/4/6 全部吃掉，只留 5 给你。

### 三条具体收益

- **一套 Schema 两处使用**：Pydantic 类既是校验规则，又能导出 OpenAPI，直接转成模型的 `tools` 定义
- **`/docs` 是可视化测试台**：不用手敲 curl，点按钮就能测正常 / 越界 / 缺字段
- **`/openapi.json` 是机器可读说明书**：阶段二的 Harness 可以直接读它生成工具注册表，不用手写

## 在计划中的位置

| 阶段   | FastAPI 的角色                                               |
| :----- | :----------------------------------------------------------- |
| 阶段一 | Lab01 用 FastAPI 把"读/写文件"暴露成 HTTP 接口               |
| 阶段二 | Harness 用 HTTP 客户端调 Lab01，解析 `tool_calls` → 分发给这些接口 |
| 阶段三 | 用 `@app.middleware("http")` 无侵入记录每个请求 → Trace 数据源 |
| 阶段五 | 用 `Depends` 做统一鉴权/权限判定，把三值权限落在请求入口     |

对应 Lab：[lab01-tool-service](../../02-labs/lab01-tool-service/README.md)

## 组成结构

```
FastAPI = Starlette（ASGI 网络层：路由、请求响应、中间件）
        + Pydantic（数据校验）
        + 自动文档（/docs、/redoc、/openapi.json）
```

FastAPI 没自己写网络层，复用成熟的 Starlette；校验层直接用了 Pydantic。它做的主要是把这两块粘得好用。

## 最小例子

```python
from fastapi import FastAPI, HTTPException
from app.schemas import ReadFileRequest, ReadFileResponse

app = FastAPI(title="Lab01 Tool Service")


@app.post("/tools/read_file", response_model=ReadFileResponse)
async def read_file(req: ReadFileRequest):
    p = safe_path(req.path)                 # 业务边界判定 → 400
    if not p.exists():
        raise HTTPException(404, detail="file not found")
    return ReadFileResponse(path=req.path,
                            content=p.read_text(encoding="utf-8"))
```

逐块说明：

| 代码                              | 作用                                                         | 常见误解                                         |
| :-------------------------------- | :----------------------------------------------------------- | :----------------------------------------------- |
| `app = FastAPI(title=...)`        | 创建应用容器，`title` 显示在 `/docs` 顶部                    | 以为这一行就启动了服务——它只是建了个空壳         |
| `@app.post("/tools/read_file")`   | **注册**路由：把函数登记进路由表                             | 以为装饰器调用了函数——**启动时函数一次都没执行** |
| `response_model=ReadFileResponse` | 出参校验 + **字段过滤**（多余字段不返回）                    | 以为只是类型声明                                 |
| `async def`                       | 协程函数                                                     | 以为 async 一定更快（见下文）                    |
| `req: ReadFileRequest`            | **核心**：类型标注决定数据来源、校验规则、错误格式、文档     | 以为参数名 `req` 有意义（无意义，类型才有意义）  |
| `safe_path`                       | 调 `safe_path()`，传 `req.path`，把返回的 `Path` 对象存进 `p`。 |                                                  |
| `raise HTTPException(400, ...)`   | 主动中止请求，框架转成 400 JSON                              | 和 422 混为一谈                                  |

### 类型标注驱动的四个推导

`req: ReadFileRequest` 这一个标注，框架同时推导出四件事：

| 推导出         | 结果                                              |
| :------------- | :------------------------------------------------ |
| **数据从哪来** | 非路径参数、非查询参数 → 从请求体取，按 JSON 解析 |
| **怎么校验**   | 用 `ReadFileRequest` 这个 Pydantic 类校验         |
| **失败怎么办** | 自动 422，`detail` 带 `loc` 定位出错字段          |
| **文档怎么写** | 把 `model_json_schema()` 塞进 `/openapi.json`     |

**"一次声明，四处生效"就是 FastAPI 的核心设计思想。** 你本来要写四遍的信息，它让你只写一遍。

## 请求生命周期

```
POST http://127.0.0.1:8000/tools/read_file   body={"path":"hello.txt"}
        │
        ▼
 uvicorn        监听 8000，收到 TCP 字节流
        ▼
 Starlette      解析成 HTTP 请求对象（方法 + 路径）
        ▼
 路由匹配        查到 read_file
        ▼
 Pydantic       body → ReadFileRequest
                不合格 → 422（流程到此结束）
        ▼
 业务代码        safe_path() → 400 | 不存在 → 404 | 正常 → 读文件
        ▼
 response_model 出参校验 + 过滤 → 序列化 JSON
        ▼
              HTTP 200 + JSON
```

**只有"业务代码"那块是你写的，其余全是框架。** 注意位置关系：**422 在业务代码之前，400/404 在业务代码之内**——这就是"两层防线"的物理证据。

## 三个"白送"的能力

### ① 自动文档

| 地址            | 是什么                           |
| :-------------- | :------------------------------- |
| `/docs`         | Swagger UI，可**直接发请求**测试 |
| `/redoc`        | ReDoc，适合阅读                  |
| `/openapi.json` | OpenAPI 规范原文（机器可读）     |

`/docs` 不是"看看的文档"，而是**可执行的测试台**。Lab01 的正常读取 / 越界 / 缺字段三种场景，在页面上点几下就能验证，比手敲 `Invoke-RestMethod` 快得多。

`/openapi.json` 则是 Agent 场景的关键：**它是"这个服务能干什么"的说明书，可直接转成模型的 tools 定义。**

### ② 参数校验 + 422

框架替你拒，带 `loc` 定位，**错误可自愈**。

### ③ `response_model` 的出参校验与过滤

| 行为     | 效果                                                  |
| :------- | :---------------------------------------------------- |
| 校验     | 你返回的对象类型不对 → 服务端 500（暴露你自己的 bug） |
| **过滤** | 返回里多了字段 → **自动丢掉，不泄露给调用方**         |
| 文档     | 生成到 OpenAPI 的响应结构                             |

## FastAPI 与 uvicorn 的关系

|            | FastAPI                       | uvicorn                          |
| :--------- | :---------------------------- | :------------------------------- |
| 是什么     | **应用**（路由表 + 处理函数） | **服务器**（监听端口、收发字节） |
| 类比       | 菜单 + 后厨                   | 门面 + 服务员                    |
| 能单独跑吗 | ❌ 不能                        | ✅ 能，但不知道处理什么           |

```
uvicorn app.main:app --reload
        └────┬────┘ └┬┘
        模块路径    应用对象名
```

| 部分       | 含义                             |
| :--------- | :------------------------------- |
| `app.main` | 找到 `app/main.py` 模块          |
| `:app`     | 模块里名为 `app` 的 FastAPI 对象 |
| `--reload` | 改代码自动重启，**仅开发用**     |

启动日志里的 `Uvicorn running on http://127.0.0.1:8000` 是 **uvicorn 在报自己在听 8000**，FastAPI 全程不知道自己跑在哪个端口。

`127.0.0.1:8000`：前者是回环地址（只有本机能访问），后者是端口号（选它只因不冲突）。

## `async def` 还是 `def`

| 写法        | FastAPI 怎么执行 | 适合                                 |
| :---------- | :--------------- | :----------------------------------- |
| `async def` | 在事件循环里跑   | 有 `await` 的异步 IO（数据库、HTTP） |
| `def`       | 自动丢进线程池   | 纯同步阻塞操作（**如读本地文件**）   |

**反直觉点：Lab01 的 `read_file` 里全是同步阻塞操作（`p.read_text()`），写成 `async def` 等于在事件循环里做阻塞操作，并发一高反而拖慢。严格说这里用普通 `def` 更合适。** 实验阶段无妨，但这是"FastAPI 并发模型"的标准考点。

## 错误状态码的分层语义

| 状态码  | 谁给                        | 语义                     | 调用方该怎么办           |
| :------ | :-------------------------- | :----------------------- | :----------------------- |
| **422** | 框架（校验失败）            | 请求体不合 Schema        | 改参数重试（**可自愈**） |
| **400** | 你的代码（`HTTPException`） | 形状对，业务规则不许     | 换思路，别盲重试         |
| **404** | 你的代码                    | 目标不存在               | 先确认存在性             |
| **413** | 你的代码                    | 请求可执行但产出超限     | 改成分批 / 分页          |
| **415** | 你的代码                    | 格式不支持（如非 UTF-8） | 换工具或先转码           |
| **500** | 框架（未捕获异常）          | 你的代码崩了             | **不可自愈，必须修代码** |

**一句话记：422 是框架替你拒的，400 是你自己拒的，500 是你的 bug。**

## 与 Flask / Django 对比

|                 | FastAPI               | Flask        | Django     |
| :-------------- | :-------------------- | :----------- | :--------- |
| 定位            | 现代 API 框架         | 极简微框架   | 全家桶     |
| 异步            | 原生 async            | 需扩展       | 部分支持   |
| 参数校验        | **内置**              | 手写         | 表单 / DRF |
| 自动文档        | **内置**              | 需插件       | 需插件     |
| 自带 ORM / 后台 | ❌                     | ❌            | ✅          |
| 适合            | **API 服务、AI 后端** | 小工具、原型 | 内容型网站 |

**Lab01 选 FastAPI 的三条具体理由：** ① 与 Pydantic 原生一体，Schema 不用改就能当工具定义；② `/docs` 能快速验证三种错误场景；③ 自带 OpenAPI，阶段二可自动发现工具。

## 常见误解

| 误解                       | 正解                                                      |
| :------------------------- | :-------------------------------------------------------- |
| 1. 装了 FastAPI 就能跑     | 还需要 ASGI 服务器（uvicorn）承载                         |
| 2. 函数名就是接口名        | 接口靠**路径字符串**匹配，函数名只影响 `/docs` 里的操作名 |
| 3. `@app.post` 会调用函数  | 只是**注册**；启动时函数一次都没执行                      |
| 4. FastAPI 负责安全        | 只管**形状**；越界、越权要业务层另做                      |
| 5. `async def` 一定更快    | 有阻塞操作时反而拖慢事件循环                              |
| 6. `/docs` 只是文档        | 是**可执行的测试台**，能直接发请求                        |
| 7. GET 和 POST 可以随便换  | GET 按规范不带 body，传 JSON 参数必须用 POST              |
| 8. 422 和 400 是同一类错误 | 422 格式错（框架给、可自愈）；400 业务不许（你给）        |

## 实验验证点

| 验证什么       | 怎么做                                              | 预期                               |
| :------------- | :-------------------------------------------------- | :--------------------------------- |
| 正常读取       | `/docs` 里调 `/tools/read_file`，`path="hello.txt"` | 200 + 内容                         |
| Schema 拦截    | `path` 传数字 `123`                                 | **422**，`loc=["body","path"]`     |
| 缺字段         | body 传 `{}`                                        | **422**，`type=missing`            |
| 业务边界       | `path="../app/main.py"`                             | **400** path escapes workspace     |
| 两层防线的位置 | 对比上面两次错误的状态码                            | 422 在前、400 在后                 |
| 出参过滤       | 给 `ReadFileResponse` 临时加字段并返回              | 响应里看不到该字段                 |
| OpenAPI 可消费 | 打开 `/openapi.json`                                | 能看到 `ReadFileRequest` 的 schema |
| 阻塞 vs 异步   | 把 `async def` 改 `def`，并发压测对比               | 观察吞吐差异                       |

## 自检问题

| 问题                                             | 常见错答                              | 正解                                                         |
| :----------------------------------------------- | :------------------------------------ | :----------------------------------------------------------- |
| 1. `{"path": 123}` 什么时候被拦？                | "在 `read_file` 函数里被拦，返回 500" | 在 **Pydantic 校验层**被拦，业务函数一行未执行；Pydantic 抛 `ValidationError`，**FastAPI 转成 422**。注意 v2 已移除 `int→str` 隐式转换（v1 会转成 `"123"` 放行） |
| 2. `@app.post` 装饰器做了什么？                  | "调用了下面的函数"                    | 只把函数**登记进路由表**。服务启动时函数不执行；收到匹配的 `POST /tools/read_file` 才查表调用。函数名与路径无关 |
| 3. 为什么 FastAPI 还要 uvicorn？                 | "uvicorn 是 FastAPI 的一部分"         | 两者是应用与服务器：FastAPI 是路由表 + 处理函数，uvicorn 才是监听端口收发字节的 ASGI 服务器。缺 uvicorn，FastAPI 只是个内存里的对象 |
| 4. `req: ReadFileRequest` 这一个标注提供了什么？ | "只是类型提示，给人看的"              | 同时决定四件事：数据来源（body）、校验规则、失败响应（422 + loc）、OpenAPI 文档。这是"一次声明、四处生效"的核心 |
| 5. `async def` 一定比 `def` 好吗？               | "异步总是更快"                        | 不是。含阻塞 IO（如本地读文件）时，`async def` 会在事件循环里阻塞，反而不如普通 `def`（框架会丢线程池）。看有没有 `await` 决定 |
| 6. 422 和 400 的区别是什么？                     | "一个是参数错，一个也是参数错"        | 422 是**格式层**拒绝（框架替你做，带 `loc`，模型可自愈改参数）；400 是**业务层**拒绝（形状正确但不允许）。两者是两层防线，顺序不可颠倒 |
| 7. `/openapi.json` 对 Agent 有什么用？           | "就是文档数据，给人看的"              | 它是**机器可读的工具说明书**：Harness 可据此生成模型的 `tools` 定义，实现"服务写完即被 Agent 发现"，避免手写工具注册表与 Schema 漂移 |

## 关联

- 概念：[pydantic-schema.md](pydantic-schema.md)（FastAPI 的校验层就是它）
- 概念：[messages-and-tockens.md](messages-and-tockens.md)（工具定义如何变成模型的输入）
- Lab：[lab01-tool-service](../../02-labs/lab01-tool-service/README.md)
- 设计笔记：[NOTES.md](../../02-labs/lab01-tool-service/NOTES.md)
- 执行日志：[2026-12-22-lab01-tool-service.md](../../03-execution-logs/2026-12-22-lab01-tool-service.md)
- 后续：阶段二 `loop-as-state-machine.md`、阶段三 Trace 设计、阶段五 `three-valued-permission.md`

## 待补

- `Depends` 依赖注入：统一鉴权 / 权限判定（阶段五）
- `@app.middleware("http")`：Trace 采集（阶段三）
- `@app.exception_handler`：把 422 的 `detail` 改造成结构化错误
- CORS：如果 Harness 跑在浏览器环境
- 部署：`--reload` 禁用于生产、多 worker 与 `--workers` 的区别