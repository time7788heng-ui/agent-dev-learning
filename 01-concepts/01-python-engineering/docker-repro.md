---
stage: 01
status: draft
tags: [docker, reproducibility, environment, sandbox]
updated: 2026-12-23
related_lab: ../../02-labs/lab01-tool-service/
---
# Docker 与环境复现

## 一句话定义

Docker 把“应用代码 + 依赖版本 + 运行环境”打包成镜像，再用镜像启动容器，从而解决“在我机器上能跑”的环境不一致问题，并为后续工具执行提供隔离边界的基础。

## 为什么需要它

Agent 项目对环境敏感：

- Python 版本、依赖版本不同，FastAPI/Pydantic 行为可能不一致
- 本地 `.venv`、系统工具、环境变量会污染运行结果
- 后续 Harness 要执行工具甚至命令，需要一个可控、可复现、可销毁的运行环境
- 面试中“你怎么保证 Agent 环境一致/隔离”的答案，起点就是容器化

## 在计划中的位置

- 阶段一：给 Lab01 加最小 `Dockerfile`，把工具服务容器化跑起来
- 阶段二：理解工具执行环境的边界
- 阶段五：容器只是隔离基础，不是绝对安全沙箱；权限、只读挂载、网络限制、非 root 用户等要额外设计

对应 Lab：[lab01-tool-service](../../02-labs/lab01-tool-service/README.md)

## 核心概念

| 概念            | 含义                                                         |
| --------------- | ------------------------------------------------------------ |
| 镜像 image      | 只读模板，包含代码、依赖、运行环境                           |
| 容器 container  | 镜像的运行实例，可启动/停止/删除                             |
| Dockerfile      | 构建镜像的说明书                                             |
| 端口映射 `-p`   | 把宿主机端口映射到容器端口                                   |
| 卷挂载 `-v`     | 把宿主机目录挂进容器，用于持久化或共享 workspace             |
| `.dockerignore` | 构建镜像时排除不该进入镜像的文件（如 `.venv`、`__pycache__`） |

## Lab01 最小 Dockerfile

在 `02-labs/lab01-tool-service/` 下新建 `Dockerfile`：

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN mkdir -p /app/workspace

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

再新建 `.dockerignore`：

```gitignore
.venv/
__pycache__/
*.pyc
.pytest_cache/
workspace/*
!workspace/.gitkeep
```

### Windows PowerShell 构建与运行

先确认已安装并启动 Docker Desktop。

```powershell
cd 02-labs\lab01-tool-service

docker build -t lab01-tool-service .

docker run --rm -p 8000:8000 lab01-tool-service
```

浏览器打开：

```
http://127.0.0.1:8000/docs
```

测试方式与本地运行一样：`write_file`、`read_file`、越界路径 400、缺字段 422。

如果想把容器内的 `workspace` 映射到宿主机目录（PowerShell 路径用绝对路径更稳）：

```powershell
docker run --rm -p 8000:8000 `
  -v "${PWD}\workspace:/app/workspace" `
  lab01-tool-service
```

**启动容器时，把你 Windows 本地的 `workspace` 文件夹，挂载到容器里的 `/app/workspace`，让工具读写的文件落在你电脑上，而不是留在随时会消失的容器里。**

| 片段                                                         | 作用                                                         |
| :----------------------------------------------------------- | :----------------------------------------------------------- |
| `docker run`                                                 | 用镜像创建并启动一个容器                                     |
| `--rm`                                                       | 容器停止后自动删除容器本身（临时容器，不堆积垃圾）           |
| `-p 8000:8000`                                               | 端口映射：宿主机 `8000` → 容器内 `8000`，这样浏览器能访问 `http://127.0.0.1:8000/docs` |
| `-v "${PWD}\workspace:/app/workspace"`                       | **卷挂载**：左边是你 Windows 当前目录下的 `workspace`，右边是容器里的 `/app/workspace` |
| ```（反引号） | PowerShell 的换行符，相当于 Linux 的 `\`，只是把一条命令拆成多行写 \| |                                                              |
| `lab01-tool-service`                                         | 使用的镜像名                                                 |

## 为什么 `.dockerignore` 很重要

- 本地 `.venv` 是 Windows 环境，复制进 Linux 容器会出问题且体积巨大
- `__pycache__`、测试缓存没必要进镜像
- `workspace` 里的临时测试文件不应打进镜像
- 镜像越小，构建和传输越快，行为越可复现

## 常见误解

- **误解 1：Docker 是虚拟机。**
  容器共享宿主机内核，比虚拟机轻量，启动快；隔离程度也不同于虚拟机。
- **误解 2：镜像和容器是一回事。**
  镜像是模板，容器是运行实例。同一个镜像可以起多个容器。
- **误解 3：有 Docker 就等于绝对安全沙箱。**
  默认容器仍有权限、网络、文件挂载等风险。生产级 Agent 工具沙箱通常还要非 root 用户、只读文件系统、限制网络、资源配额、超时与销毁策略。
- **误解 4：容器里改了文件，宿主机一定同步。**
  没有 `-v` 挂载时，容器内文件随容器生命周期变化；挂载后才与宿主机共享目录。

## 自检问题

1. 镜像和容器的区别是什么？
2. 为什么 `.dockerignore` 里要排除 `.venv`？
3. 为什么说 Docker 只是隔离基础，不等于完整沙箱？
4. `-p 8000:8000` 和 `-v ...` 分别解决什么问题？
5. 容器里服务为什么要监听 `0.0.0.0` 而不是 `127.0.0.1`？

## 关联

- 概念：[async-basics.md](https://async-basics.md/)
- 概念：[pydantic-schema.md](https://pydantic-schema.md/)
- Lab：[lab01-tool-service](https://../02-labs/lab01-tool-service/README.md)
- 后续：阶段五 OpenHarness 沙箱与权限治理

```
---

### 3. 保存后顺手做的事

1. 在 `01-concepts/01-python-engineering/` 下放好这两篇。
2. 在 `02-labs/lab01-tool-service/` 下加 `Dockerfile` 和 `.dockerignore`。
3. 用 Docker Desktop 跑一次 `docker build` 和 `docker run`，打开 `/docs` 测一遍。
4. 把“本地跑”和“容器跑”的观察补进当天执行日志。
5. 更新 `00-meta/progress.md`，把阶段一的四项都打勾。
6. `git add .` → `git commit -m "feat(stage1): 补全 async 与 Docker 概念，Lab01 容器化"` → `git push`。

如果 Windows 上没装 Docker Desktop，可以先只写概念笔记和文件，安装后再跑容器；但阶段一要闭环，建议把这次容器运行补上。
```