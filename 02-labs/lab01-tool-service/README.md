# Lab01 最小工具服务

## 目标
用 FastAPI + Pydantic 暴露两个文件工具端点，带 Schema 校验和 workspace 路径边界检查。

## 整体结构

```t
lab01-tool-service\
├── README.md
├── NOTES.md
├── requirements.txt
├── app\
│   ├── __init__.py
│   ├── main.py
│   └── schemas.py
└── workspace\
    └── .gitkeep
```

## 每个文件的作用

| 文件               | 作用                                                         |
| ------------------ | ------------------------------------------------------------ |
| `requirements.txt` | 锁定依赖：fastapi、uvicorn、pydantic                         |
| `app\__init__.py`  | 让 `app` 成为可导入的 Python 包                              |
| `app\schemas.py`   | 定义请求/响应的 Pydantic Schema，负责参数形状校验            |
| `app\main.py`      | FastAPI 入口：注册端点、执行 workspace 路径边界检查、读写文件 |
| `workspace\`       | 工具实际操作的隔离目录，防止直接读写项目其他位置             |
| `NOTES.md`         | 设计取舍、踩坑、限制与后续改进                               |

## 调用关系

```mermaid
flowchart LR
    A[浏览器 /docs 或 HTTP 请求] --> B[FastAPI main.py]
    B --> C[Pydantic schema 校验]
    C -->|422| D[返回校验失败]
    C -->|通过| E[safe_path 检查]
    E -->|越界 400| D
    E -->|合法| F[读写 workspace 文件]
    F --> G[Response Schema 序列化并返回]
```

## 如何构建

1. 创建目录和空文件。
2. 写 `requirements.txt`。
3. 写 `app\schemas.py` 定义 `ReadFileRequest / WriteFileRequest` 等模型。
4. 写 `app\main.py`，创建 FastAPI app，注册 `/tools/read_file`、`/tools/write_file`，并加 `safe_path()`。
5. 建虚拟环境并安装依赖。

## 如何运行（Windows PowerShell）

### 用本地虚拟环境启动

```bash
cd D:\A\github_project\agent-dev-learning\02-labs\lab01-tool-service
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
cd 02-labs\lab01-tool-service
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

打开：

```text
http://127.0.0.1:8000/docs
```

停止服务：终端按 `Ctrl + C`。

### 用 Docker 启动

单行命令，直接复制最稳：

```powershell
docker run --rm -p 8000:8000 -v "${PWD}\workspace:/app/workspace" lab01-tool-service
```

打开

```
http://127.0.0.1:8000/docs
```

### 如何选择

#### 1. 环境复现：把“在我电脑上能跑”变成“在哪都能跑”

本地 `.venv` 依赖你电脑上的 Python 版本、系统环境、已装依赖。换一台机器，可能：

- Python 版本不同，Pydantic/FastAPI 行为有差异
- 依赖版本漂移，接口行为变化
- 系统缺少某些库或路径规则不同

Docker 把 `python:3.12-slim + requirements.txt + app 代码` 冻进镜像。目标机器只要装了 Docker，`docker build` 或 `docker load` 之后，运行结果一致。

**对应面试题**：“你怎么保证 Agent 工具环境一致、可复现？” → 镜像 + 依赖锁定 + `.dockerignore` 排除本地污染。

#### 2. 隔离边界：工具不该直接碰你的整个电脑

Agent 的工具会读写文件、执行命令。如果不隔离，模型传一个越界路径、写错文件，可能直接污染你的项目甚至系统。

Lab01 里已经有两层边界：

- 代码层：`safe_path()` 限制路径必须在 `workspace` 内
- 容器层：容器有自己的文件系统，`/app/workspace` 和宿主机隔离；只有你显式 `-v` 挂载的目录才共享

你写的：

```powershell
-v "${PWD}\workspace:/app/workspace"
```

意思就是：**只允许容器内工具写这个挂载目录，容器其他部分不碰你本机项目。** 这就是后面 Harness 沙箱思想的雏形。

**对应面试题**：“工具执行怎么隔离？” → Docker 容器 + 只挂载 workspace + 路径校验 + 后续加非 root、只读文件系统、网络限制、超时。

#### 3. 交付与部署单元：别人拿到就能运行

部署到服务器时，你交付的不是“请先装 Python 3.12、pip install 这些包”，而是一个镜像 + 一条运行命令。CI、服务器、其他机器都能用同一套方式启动。

#### 4. 为阶段五 Harness 沙箱打底

阶段五会学 OpenHarness 的权限、审批、沙箱。Docker 是那个方向的入门：先理解**镜像/容器/端口映射/卷挂载/隔离边界**，再学更细的权限决策和资源限制。

同时要清醒：**Docker 不是完整安全沙箱**。默认容器仍可能共享内核、有网络、有权限。真正生产级还要非 root、只读挂载、资源配额、网络限制、超时销毁。这一点写进笔记，面试时能体现工程判断。

- **开发循环**：本地 `.venv` 改代码 → 测接口 → 跑测试
- **里程碑/收尾**：`docker build` → `docker run` → 再跑一遍关键测试 → 记录到执行日志

## 如何测试

### 1. 正常写入
POST `/tools/write_file`

```json
{
  "path": "hello.txt",
  "content": "hello agent"
}
```

预期：200，返回 `bytes_written`。

### 2. 正常读取
POST `/tools/read_file`

```json
{
  "path": "hello.txt"
}
```

预期：200，`content` 为 `hello agent`。

### 3. 越界路径
POST `/tools/read_file`

```json
{
  "path": "../app/main.py"
}
```

预期：400，`path escapes workspace`。

### 4. 缺字段
POST `/tools/read_file`

```json
{}
```

预期：422，Pydantic/FastAPI 校验失败。

## 当前限制

- 只有读写两个工具，没有删除/执行命令。
- 路径安全只在 `safe_path()` 里做，还没有统一权限策略。
- 没有 Trace 记录和自动化测试。

## 关联

- 执行日志：[2026-12-22-lab01-tool-service](../../../03-execution-logs/2026-12-22-lab01-tool-service.md)