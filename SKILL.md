---
name: agent-baton
description: 用户明确要求通过 Agent Baton MCP、baton.cmd 或安装路径委派 CodeBuddy、DeepSeek Harness 时使用。支持 Windows 项目委派、静默等待、审批、续聊和验收。普通编程请求不自动委派。
---

# Agent Baton 委派

按用户指定的入口操作。未指定入口且已提供 `baton_send` 时优先使用 MCP。只通过一个入口派发任务。子助手直接操作目标项目的真实文件。

## MCP 委派与等待

1. 调用一次 `baton_send`，传目标项目绝对路径 `cwd`、任务 `message`、用户指定的 `harness`、`model` 和档位。默认省略 `timeout_ms` 和 `background`，遵循当前服务的等待策略。后台回执仅表示已受理。续聊沿用原 cwd、harness、session_id。
2. 前台等待时，如果 Codex 外层执行器支持 `yield_time_ms`，首次调用和后续等待都使用工具说明建议的毫秒数，默认 3540000（59 分钟），受限时取客户端允许的最长时长。这个参数只属于外层执行器，不传给 MCP。
3. 若外层返回 `Script running`，立即用同一个 `cell_id` 继续等待。此时原调用仍在进行，不再调用 `baton_wait`，不重发，不轮询历史、文件或进程。除用户询问或需要介入外，静默等待期间不发例行进度消息。
4. 收到 MCP 的 `state: wait_timeout` 才按 `next` 操作。自动续等时用原 `run_ids` 调用 `baton_wait`。定期汇报只用返回的进度，自主监督可在间隔结束时按需只读核实。关闭续等时报告未完成并保留 ID。并行派发后可用一次 `baton_wait` 等待多个 ID。
5. `awaiting_dialog` 表示本机正在等待用户决定，保持等待。`needs_input` 时立即转达 `action`，由用户本人处理，之后用原 ID 续等。不要代为审批。回执丢失时用 `baton_history` 核对后再决定是否派发。

## 按路径使用命令行

用户指定命令行时，在 Agent Baton 安装目录定位 `baton.cmd`。单独安装的技能目录只含说明，不含程序。未提供安装路径且无法定位时询问用户。保持终端位于目标项目，或用 `--cwd` 指定目标绝对路径。

DeepSeek Harness 使用 `--harness dsh`，CodeBuddy 内的 DeepSeek 模型仍使用 `--harness codebuddy`。DSH 不支持 baton_open 或指定上下文长度，使用 models 查询原生选项。桌面后端的审批和提问由用户在 Harness 中处理，保持等待，不运行 approve.cmd。仅在用户需要查找已有桌面会话时使用 `history --harness dsh --native-sessions --cwd .`，MCP 对应 `baton_history` 的 `native_sessions=true`、`harness=dsh` 和绝对目录。

在 PowerShell 中将示例路径、助手、模型和正文换成用户指定的值。用户指定助手时必须传入对应的 `--harness`，不支持的助手请说明原因，不自行替换。用户只说模型系列时按原词传入，例如 `--model deepseek`，不要猜具体版本。未指定助手或模型时分别省略对应参数，交给本机委派设置选择。正文用 UTF-8 标准输入，避免批处理解释特殊字符。按用户授权描述任务范围、约束和验收要求。

```powershell
$baton = 'D:\Agent Baton MCP\baton.cmd'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
@'
只读检查当前项目的启动入口，列出文件路径和依据。不要修改文件。
'@ | & $baton run --harness dsh --model deepseek-v4.1-flash --stdin
```

成功发出后，`run` 输出两行 JSON，先是回执（保留 run_id、session_id、cwd、harness），再是一次阻塞等待的结果。默认等待 240 秒。给终端命令留足启动和等待时间。若终端限制较短，用 `--timeout-ms 40000` 缩短单次等待。终端返回后台进程句柄时继续等待该进程，不要再次发送。

## 思考与窗口

- 未指定时省略对应参数。用户说“最高思考等级和最高上下文”时传 `--effort highest --context-window highest`，最低用 `lowest`。明确要求高档传 `high`，明确指定 Max 档传 `max`，开启或关闭思考用 `enabled` 或 `disabled`。指定 1M 传 `--context-window 1M`。原生设置用 `default`。MCP 对应参数是 `effort` 和 `context_window`。
- 模型有歧义时同时列出候选中已有的 efforts 和 max_input_tokens，保留原档位要求等待用户选择。标称上限不能当作已启用窗口。用 `models --details` 按需查询当前会话，不要为每个候选创建会话。
- 出现 `effort_unsupported`、`context_window_unsupported`、`context_window_unverified`、`option_unverified` 或回读失败时，不调用 wait，不自行降级。说明限制并询问用户。成功回执的 effort 和 context_window 是发送前观测值，null 表示未知。

## 处理结果

仅有 run_id 时才等待。若回执有 skipped，说明前面的助手在发送前被跳过，向用户说明实际助手与模型。

- `model_ambiguous` 尚未发送。列出 candidates 中的完整 ID、名称及默认项，询问用户。确认后使用返回的 harness 和选定的完整模型 ID 发送一次，续聊保留原 session_id。
- `model_not_found` 尚未发送。说明请求的模型、检查过的助手及可用数量，询问是否查看模型列表或更换模型。不要擅自省略模型或改用另一助手。

- 命令行返回 `wait_timeout` 时用同一 ID 执行 `& $baton wait --run-id $id`，不要轮询 history。遇到审批时遵循上面的人工处理规则。
- `turn_ended` 时检查 summary、review、failed_tools、changed_files、tests 和 actual_model。缺少报告表示未知。工具已结束或退出码为零都不能替代独立验收。桌面 `user_intervened` 表示有额外输入。按任务核对工作区差异和测试结果。
- 摘要截断且需要原文时，调用 `baton_result` 或 `result --run-id ID`，按 next_offset 翻页直到 null。检查 coverage，tail 表示只保留尾部，summary_only 表示仅有摘要。不要重新发送任务来索取同一份回执。
- `interrupted`、`incomplete`、`cancelled` 或命令报错时说明原因。认证问题交由用户在 AgentBaton.pyw 处理，不自动换助手或重发。
- 命令行发送回执丢失时先用 `& $baton history --cwd .` 核对，避免重复派发。不要输出本机配置、凭据或私密对话。

## 其他命令行操作

- 并行任务可用 `send` 代替 `run`，再以多个 `--run-id` 调用一次 `wait`。任一任务返回后移除已处理的 ID。
- 续聊用相同目录、助手和 `--session-id`。查询模型用 `models --harness dsh` 或 `models --harness codebuddy`，可能创建空会话。
- 仅在用户要求取消时调用 `cancel --run-id`，再等待终态。仅 CodeBuddy 支持 `open --run-id`。
- 参数速查用 `& $baton --help`。每次独立的 PowerShell 调用都要重新设置路径和编码。
