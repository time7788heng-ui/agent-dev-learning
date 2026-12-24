# Lab02 设计笔记

记录这个最小 Harness 的设计取舍、踩坑、与生产级实现的差距，以及后续改进方向。

## 1. 为什么用显式状态机，而不是 while + 布尔标志

最小 Loop 很容易写成：

```python
while not done:
    resp = call_model()
    if resp.tool_calls:
        execute()
    else:
        break
```

## 2. 为什么工具失败要回注，而不是抛异常

`execute_tool` 对三类失败都返回结构化 dict，`is_error=True`：

- 工具不在白名单：`tool_not_allowed`
- Pydantic 校验失败：`validation_error`
- 路径越界：`path_escapes_workspace`
- 文件不存在：`file_not_found`

原因是：**工具错误也是 observation**。模型看到错误后可能修正参数、换工具或换方案；直接抛异常会中断 Loop，丢掉自纠机会。

只有不可恢复的系统级故障（例如进程被杀、模型服务完全不可用）才应终止整个任务。这类故障后续应映射到 `FAILED` 并配合重试/熔断策略。

## 3. 为什么 Trace 和 checkpoint 分开存

|      | Trace                                                        | checkpoint                                                   |
| :--- | :----------------------------------------------------------- | :----------------------------------------------------------- |
| 用途 | 观测、评测、审计、回放                                       | 恢复现场                                                     |
| 形态 | append-only 的 JSONL 事件流                                  | 某一时刻的完整状态快照                                       |
| 内容 | step_id、event_type、tool_name、args、args_source、policy_decision、result_summary | task、state、turns、step_id、messages、processed_tool_call_ids、side_effect_ids |
| 受众 | 人、评测器、审计工具                                         | Harness 恢复逻辑                                             |

如果把所有 Trace 塞进 checkpoint，文件会膨胀；如果把调试信息塞进 `messages`，会污染模型上下文并浪费窗口。两者用 `step_id` 关联即可。

## 4. 为什么 resume 要记录 processed_tool_call_ids

恢复时如果直接重放当前 assistant 的 `tool_calls`，可能重复执行已经完成的副作用，比如 `write_file`。

当前实现：

- 每次工具执行后把 `call_id` 写入 `processed_tool_call_ids`，并保存 checkpoint。
- `_execute_pending_tools` 遇到已存在的 `call_id` 会记录 `tool_skipped_idempotent` 并跳过。
- 对有副作用的工具还生成 `side_effect_id`，便于后续做业务级幂等或审计。

验证方式：

```powershell
.\.venv\Scripts\python.exe run.py --reset --stop-after-tools 2
.\.venv\Scripts\python.exe run.py --resume
```

Trace 中应看到 `write_file` 没有再次执行。

这只是一个最小幂等机制；真实系统中还需要工具自身幂等设计、外部事务 ID、去重表或补偿逻辑。

## 5. 为什么 MockLLM 优先

阶段二的核心是验证 **Harness 控制逻辑**，不是验证某个模型聪不聪明。

先用 `MockLLM` 的好处：

- 不依赖网络、API Key、模型版本波动
- 行为确定：先 read，再 write，再结束
- 能精确验证状态流转、Trace 字段、验收条件、resume 幂等
- 失败时能明确区分是 Harness 代码问题还是模型行为问题

接真实模型后，差异主要体现在：

- 模型可能选错工具、传错参数、提前声称完成
- 需要用 Trace 定位偏离点，必要时改 Prompt 或工具描述
- 非确定性需要阶段三的回归集和 Trace 断言来兜底

## 6. Windows 编码踩坑：UTF-8 BOM

在 Windows PowerShell 5.1 里执行：

```powershell
Set-Content -Encoding utf8 .\workspace\output.txt "# Agent Harness Lab02"
```

会写入 UTF-8 BOM（`\ufeff`）。Python 用 `encoding="utf-8"` 读出字符串是 `'\ufeff# Agent Harness Lab02'`，导致 `startswith("#")` 为 `False`，验收报“output.txt 不以标题开头”。

修复方式：

- 读写文本统一用 `encoding="utf-8-sig"`，自动兼容有无 BOM
- 代码里修改了 `harness\acceptance.py` 和 `harness\tools.py`
- 测试写入文件时也可以直接用 Python `write_text(..., encoding="utf-8")` 避免 BOM

面试可讲点：**文件编码和不可见字符会导致确定性断言出现“看起来对但测试失败”的情况，排查时要看 `repr()` 而不是肉眼看内容。**

## 7. 验收为什么必须是确定性代码

`acceptance.check_acceptance` 检查：

1. `output.txt` 存在
2. 内容非空
3. 以 `#` 开头
4. 与 `README.md` 第一个标题完全一致

模型在 `PLANNING` 阶段不调用工具时只代表“它暂时不再请求动作”，不代表目标已达成。`OBSERVING` 用代码判定，失败则回到 `PLANNING` 或达到 `max_turns` 后 `FAILED`。

面试关联问题：

- 工具返回成功但业务没成，怎么发现？→ 业务级确定性验收 + Trace 断言
- 什么时候用 LLM-as-Judge？→ 开放文本质量等代码难断言场景，需固定版本、多次重复、保留确定性检查

## 8. 与生产级 Harness 的差距（后续阶段补）

当前是最小闭环，故意保留以下缺口：

| 缺口                                              | 后续在哪里补                             |
| :------------------------------------------------ | :--------------------------------------- |
| 事件是扁平列表，不是嵌套生命周期                  | 阶段四读 Pi 的 `AgentEvent` 事件模型     |
| checkpoint 是线性快照，不支持会话树分叉           | 阶段四读 Pi 的 JSONL + `parent` 指针设计 |
| 没有上下文预算、截断、Compaction                  | 阶段四 Compaction 策略与实验             |
| 没有三值权限 allow/deny/ask 与审批状态            | 阶段五 OpenHarness 权限判定链            |
| 没有超时、重试、资源限制                          | 阶段五沙箱治理                           |
| 没有 pytest 回归集、Trace 断言、首错定位、CI 门禁 | 阶段三 Lab03                             |

## 9. 面试时怎么讲 Lab02

可以按这个顺序讲：

1. **问题**：Agent 行为非确定性，不能靠 demo 式 while 循环保证可控。
2. **方案**：显式状态机 + 白名单 Schema 工具层 + 结构化 Trace + checkpoint/resume + 确定性验收。
3. **关键细节**：
   - 工具失败作为 observation 回注，让模型自纠
   - `OBSERVING` 解耦执行与验收，不信模型自述完成
   - `processed_tool_call_ids` 防止 resume 重复副作用
   - Trace 记录 `args_source / policy_decision / side_effect_id`
   - Windows BOM 导致验收失败的排查
4. **验证**：Mock 模式正常跑、`--stop-after-tools 1` 中断后 `--resume` 到 `COMPLETED`，Trace 中出现 `tool_skipped_idempotent`。
5. **边界**：明确说当前还缺 Compaction、三值权限、会话树、回归集，后续阶段分别补。

## 10. 后续改进清单

□ 工具按只读/可变分类，支持并行只读工具

□ Trace 增加嵌套 run_id / turn_id 或改成事件流

□ checkpoint 支持历史节点分叉回放

□ 增加上下文 token 估算与截断

□ 增加 `WAITING_APPROVAL` 状态与三值权限

□ 把验收从任务写死改为可配置 checker

□ 接入 pytest 回归集与 Trace 断言

```
---

保存后建议顺手更新 `.gitignore`，避免提交运行时生成文件：

```gitignore
02-labs/lab02-min-harness/workspace/output.txt
02-labs/lab02-min-harness/traces/*.jsonl
02-labs/lab02-min-harness/checkpoints/*.json
```

保留 `traces\.gitkeep`、`checkpoints\.gitkeep`、`workspace\README.md`。然后更新 `00-meta\progress.md` 阶段二并提交：

```powershell
cd D:\A\github_project\agent-dev-learning
git status
git add .
git commit -m "docs(lab02): 补充最小 Harness 的 README 与设计笔记"
git push
```