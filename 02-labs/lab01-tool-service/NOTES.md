# Lab01 设计笔记

## 为什么用 FastAPI + Pydantic
- FastAPI 自带 OpenAPI `/docs`，方便手动测试
- Pydantic 在进入业务逻辑前做参数形状校验
- 后续 Agent Harness 可以直接复用同一套 Schema 生成工具定义

## 为什么有 400 和 422 两种错误
- 422：请求体不符合 Schema，缺字段/类型错
- 400：Schema 通过，但业务规则不允许，例如路径逃出 workspace
- 这说明 Schema 校验和业务边界校验是两层防线

## 踩坑记录
- Windows 下不要用 `mkdir -p` / `touch`
- PowerShell 激活 venv 可能被策略拦截，直接用 `.venv\Scripts\python.exe`
- 路径判断用 `resolve()` + `base in p.parents`，避免 `..` 绕过

## 下一步改进
- 加自动化测试
- 加 Dockerfile
- 加 Trace 记录