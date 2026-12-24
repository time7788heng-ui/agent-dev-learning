---
stage: 01
status: draft
tags: [async, asyncio, fastapi, io-bound]
updated: 2026-12-23
related_lab: ../../02-labs/lab01-tool-service/
---

# Async 基础

## 一句话定义

`async/await` 是单线程内通过“遇到 I/O 等待就让出控制权”来实现并发的方式；`async def` 不会让函数自动并行，只有遇到 `await` 且等待的是异步 I/O 时，事件循环才会切换到其他任务。

## 为什么需要它

Agent Loop 里大量时间花在“等”上：

- 等 LLM API 返回
- 等工具的网络请求返回
- 等文件/子进程/数据库 I/O

如果这些等待是同步阻塞的，一个请求卡住，整个服务就不能处理别的请求。理解 async 的边界，才能判断：哪些工具应该写成异步，哪些必须丢到线程池/进程池，哪些地方看起来用了 `async` 其实仍然在阻塞事件循环。

## 在计划中的位置

- 阶段一：Lab01 用 FastAPI 暴露工具端点，理解 `async def` 端点与同步阻塞调用的区别
- 阶段二：手写 Agent Loop 时，模型调用与工具调用大多是 I/O，需要合理安排 async
- 阶段三/五：并发工具执行、超时控制、审批挂起都依赖对事件循环的理解

对应 Lab：[lab01-tool-service](../../02-labs/lab01-tool-service/README.md)

## 核心心智模型

- **事件循环**：一个循环，负责调度所有协程任务。
- **协程（coroutine）**：`async def` 定义的函数，调用后返回协程对象，需要被 `await` 或调度。
- **`await`**：当前协程在这里暂停，把控制权交还事件循环；等这个异步操作完成后再继续。
- **并行 vs 并发**：asyncio 默认是单线程并发，适合 I/O 密集；CPU 密集计算需要 `to_thread` 或进程池，否则会堵住事件循环。

## 最小例子

### 顺序等待 vs 并发等待

```python
#单线程异步调度库
import asyncio
#这是个协程函数，调用它返回协程对象
async def fake_llm_call(name: str, delay: float) -> str:
    await asyncio.sleep(delay)  # 模拟网络 I/O，会让出控制权
    return f"{name} done"  #睡醒后返回字符串

# B 的协程对象是在 A 彻底结束后才被创建的。 也就是说，B 从头到尾都没机会和 A 同时存在。
async def main():
    # 顺序：总耗时约 2 秒
    r1 = await fake_llm_call("A", 1.0)
    r2 = await fake_llm_call("B", 1.0)

    # 并发：总耗时约 1 秒
    results = await asyncio.gather(  #把这两个协程同时登记为任务，让事件循环一起推进
        fake_llm_call("A", 1.0),
        fake_llm_call("B", 1.0),
    )
    print(results)

asyncio.run(main())
```

### 为什么同步阻塞会卡住事件循环

```py
import time
import asyncio

async def bad_tool():
    time.sleep(2)  # 阻塞整个线程，事件循环无法切换
    return "done"

async def good_tool():
    await asyncio.sleep(2)  # 让出控制权，其他协程可以运行
    return "done"
```

在 `async def` 里调用 `time.sleep`、`requests.get`、同步文件大读写、`subprocess.run`，都会把事件循环卡住。需要改成异步库（`httpx.AsyncClient`、`aiofiles`）或用 `await asyncio.to_thread(...)` 把阻塞调用放到线程里。

### FastAPI 里的一个实用区别

```py
from fastapi import FastAPI

app = FastAPI()

@app.get("/async")
async def async_endpoint():
    # 如果这里放同步阻塞调用，会卡住事件循环
    return {"ok": True}

@app.get("/sync")
def sync_endpoint():
    # FastAPI 会把普通 def 放到线程池里执行，避免阻塞事件循环
    return {"ok": True}
```

所以在 FastAPI 里不是“所有接口都该写 `async def`”。**如果内部全是同步阻塞库调用，用普通 `def` 反而更安全**；如果是真正的异步 I/O，才用 `async def` 并 `await` 异步库。

## 常见误解

- **误解 1：`async def` 会自动并发。**
  不会。没有 `await` 或 `gather/create_task` 调度，它仍然按顺序执行。
- **误解 2：在 `async def` 里调同步函数也没关系。**
  短时间还好，长时间阻塞会卡住整个事件循环。Agent 工具里这种坑很常见。
- **误解 3：异步一定比同步快。**
  异步主要提升吞吐和并发等待效率，不加速单次 CPU 计算。CPU 密集反而应交给线程/进程或队列。
- **误解 4：工具并行总是安全的。**
  只读工具可以并行；可变工具（写文件、执行命令、改数据库）通常应串行或走审批，后面阶段二/五会展开。

## 自检问题

- `await asyncio.sleep(1)` 和 `time.sleep(1)` 在事件循环里的区别是什么？
  - 两者都会 "等 1 秒"，区别在于这 1 秒里唯一的那个线程在干什么：前者把线程还回循环，后者霸占线程不放。
- 为什么 FastAPI 的 `async def` 端点里写同步阻塞代码会拖慢其他请求？
  - 因为所有 `async def` 端点共享同一个事件循环，也就是同一个线程。阻塞的不是 "你这个请求"，而是 "整个调度器"。
- 什么情况下应该用普通 `def` 端点或 `asyncio.to_thread`？
  - 整段都阻塞 → 用 `def`（让框架丢线程池，改一个词）；局部阻塞、其余异步 → 用 `to_thread`（但记住线程池有限、GIL 不救计算、还会引入让出点）；CPU 密集 → 两者都不合适。
- 为什么“只读工具可并行、可变工具要串行或审批”和 async 的边界有关？
  - 并发安全 = "交错是否无害"；只读无害可并行，可变有害要串行，审批再叠加 TOCTOU

## 关联

- Lab：[lab01-tool-service](https://../02-labs/lab01-tool-service/README.md)
- 后续：阶段二 `loop-as-state-machine.md`、阶段三超时/重试设计