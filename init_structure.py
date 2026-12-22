from pathlib import Path

ROOT = Path(".")

dirs = [
    "00-meta",
    "01-concepts",
    "02-labs",
    "03-execution-logs",
    "04-reading",
    "05-projects",
    "06-interview",
    "templates",
    "assets/diagrams",
]

files = {
    "README.md": """# Agent 开发岗学习仓库

面向 Agent 开发工程师岗位的系统学习记录：概念笔记、最小 Harness 实验、评测回归、Pi 源码精读、OpenHarness 权限补齐，以及简历项目。

## 导航

| 目录 | 内容 | 入口 |
|---|---|---|
| `00-meta` | 路线、术语、规范、进度 | [roadmap](00-meta/roadmap.md) · [glossary](00-meta/glossary.md) · [progress](00-meta/progress.md) |
| `01-concepts` | 一概念一文件的稳定知识 | [概念索引](01-concepts/README.md) |
| `02-labs` | 学习实验代码与实验记录 | [Lab 索引](02-labs/README.md) |
| `03-execution-logs` | 按日期的执行日志 | [日志索引](03-execution-logs/README.md) |
| `04-reading` | Pi / OpenHarness 源码精读 | [精读索引](04-reading/README.md) |
| `05-projects` | 简历项目成品 | [项目索引](05-projects/README.md) |
| `06-interview` | 面试问答与简历 bullet | [面试索引](06-interview/README.md) |
| `templates` | 笔记模板 | — |

## 当前进度

见 [00-meta/progress.md](00-meta/progress.md)。

## 说明

本仓库为个人学习记录。`01-concepts/` 中标记 `status: stable` 的内容为已整理笔记；`draft` 为进行中草稿，可能存在不准确之处。可运行代码在 `02-labs/` 和 `05-projects/`。
""",
    "01-concepts/README.md": "# 概念索引\n\n一概念一文件。\n",
    "02-labs/README.md": "# Lab 索引\n\n按 lab 编号记录学习实验代码。\n",
    "03-execution-logs/README.md": "# 执行日志索引\n\n按日期记录执行过程。\n",
    "04-reading/README.md": "# 源码精读索引\n\nPi / OpenHarness 精读笔记。\n",
    "05-projects/README.md": "# 项目索引\n\n简历项目成品。\n",
    "06-interview/README.md": "# 面试索引\n\n面试问答与简历 bullet。\n",
    "00-meta/roadmap.md": "# 学习路线\n\n- 阶段一：Python 工程底座\n- 阶段二：手写最小 Harness\n- 阶段三：评测与回归\n- 阶段四：Pi 源码精读\n- 阶段五：OpenHarness + 简历项目\n",
    "00-meta/glossary.md": "# 术语表\n\n| 术语 | 解释 | 笔记 |\n|---|---|---|\n| Agent Loop | 模型决策→工具执行→结果回注 | 待写 |\n| Harness | 模型外围管控系统 | 待写 |\n| Trace | 结构化执行记录 | 待写 |\n| Compaction | 上下文压缩 | 待写 |\n",
    "00-meta/conventions.md": "# 笔记规范\n\n- 概念文件：英文 kebab-case\n- 执行日志：YYYY-MM-DD-labXX-主题.md\n- 实验记录：expXXX-主题.md\n- 链接一律用相对路径\n",
    "00-meta/progress.md": "# 进度\n\n## 阶段一\n- [ ] 概念笔记\n- [ ] Lab01\n- [ ] 执行日志\n\n## 阶段二\n- [ ] 概念笔记\n- [ ] Lab02\n- [ ] 执行日志\n",
    "templates/concept-note.md": """---
stage:
status: draft
tags: []
updated:
related_lab:
---

# 概念名

## 一句话定义

## 为什么需要它

## 在计划中的位置

## 最小例子

## 常见误解

## 自检问题

## 关联
""",
    "templates/execution-log.md": """# YYYY-MM-DD LabXX 主题

## 本次目标

## 前置概念

## 执行步骤

## 关键输出

## 结论

## 下一步

## 关联
""",
    "templates/reading-note.md": """# 项目/章节名

## 核心问题

## 架构位置

## 关键代码路径

## 与我自己的实现差异

## 可借鉴决策

## 风险与边界
""",
    "templates/experiment-record.md": """# expXXX 实验主题

## 假设

## 变量

## 指标

## 结果

## 结论

## 风险
""",
}

for d in dirs:
    Path(d).mkdir(parents=True, exist_ok=True)

for rel, content in files.items():
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_text(content, encoding="utf-8")
        print(f"created: {rel}")
    else:
        print(f"exists, skip: {rel}")

print("done.")