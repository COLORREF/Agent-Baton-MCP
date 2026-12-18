---
name: agent-baton
description: 用户明确要求通过 Agent Baton、baton.cmd 或其安装路径委派 WorkBuddy、CodeBuddy 时使用。在 Windows 当前项目中发出任务、等待完成或人工审批、续聊并验收。普通编程请求不自动委派。
---

# 通过路径委派

使用本文件同目录的 `baton.cmd`，不需要注册 MCP、安装技能、启动新 Codex 或阅读源码。安装目录只用于定位命令。保持当前终端位于用户要委派的项目，或用 `--cwd` 指定该项目绝对路径。子助手直接操作真实文件。

## 发送并等待

在 PowerShell 中将示例路径、助手、模型和正文换成用户指定的值。用户指定助手时必须传入对应的 `--harness`，不支持的助手请说明原因，不自行替换。用户只说模型系列时按原词传入，例如 `--model deepseek`，不要猜具体版本。未指定助手或模型时分别省略对应参数，交给本机委派设置选择。正文用 UTF-8 标准输入，避免批处理解释特殊字符。按用户授权描述任务范围、约束和验收要求。

```powershell
$baton = 'D:\Agent Baton MCP\baton.cmd'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
@'
只读检查当前项目的启动入口，列出文件路径和依据。不要修改文件。
'@ | & $baton run --harness workbuddy --model deepseek-v4.1-flash --stdin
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

- `wait_timeout` 只代表本次等待到期。用同一 ID 执行 `& $baton wait --run-id $id`，不要轮询 history。
- Windows 弹窗审批期间继续等待。返回 `needs_input` 时立即将 action 中的备用命令展示给用户，由本人处理。不要代为审批。处理后继续 wait。
- `turn_ended` 时检查 summary、failed_tools、reported_diffs，并按任务独立核对文件、差异和测试结果。摘要可能截断。
- `interrupted`、`incomplete`、`cancelled` 或命令报错时说明原因。认证问题交由用户在 AgentBaton.pyw 处理，不自动换助手或重发。
- 发送回执丢失时先用 `& $baton history --cwd .` 核对，避免重复派发。不要输出本机配置、凭据或私密对话。

## 其他操作

- 并行任务可用 `send` 代替 `run`，再以多个 `--run-id` 调用一次 `wait`。任一任务返回后移除已处理的 ID。
- 续聊用相同目录、助手和 `--session-id`。查询模型用 `models --harness workbuddy` 或 `models --harness codebuddy`，可能创建空会话。
- 仅在用户要求取消时调用 `cancel --run-id`，再等待终态。仅 CodeBuddy 支持 `open --run-id`。
- 参数速查用 `& $baton --help`。每次独立的 PowerShell 调用都要重新设置路径和编码。
