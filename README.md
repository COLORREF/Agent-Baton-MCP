# Agent Baton MCP

Agent Baton MCP 让 Windows 上的 Codex 把任务委派给其他编程助手。Codex 负责拆解任务和验收结果，子 Agent 在完整项目目录中沿用原生账号、模型和权限。Agent Baton 宿主通过 ACP 或桌面插件委派任务。默认静默等待本轮结束，再把结果交回 Codex。

| 适配器 | 所需软件 | 查看结果 |
| --- | --- | --- |
| `dsh` | [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 桌面版或 ACP 服务 | 桌面原生会话与审批，或 ACP 本机审批，均支持续聊 |
| `codebuddy` | [CodeBuddy Code 完整版](https://www.codebuddy.cn/docs/cli/quickstart) | `baton_wait` 或官方 Web UI，可在网页续聊 |

## 快速开始

1. 准备 Windows、可执行终端命令的 Codex、Node.js 22.15+ 和带 Tkinter 的 Python 3.10+。另行安装所选助手，DSH 的 Node.js 要求取决于版本。
2. 打开 `AgentBaton.pyw`，在“常规与接入”选择 `node.exe`（PATH 中已有可留空），按需启用适配器并保存。
   - **DeepSeek Harness** 新配置默认选择桌面版。完全退出 Harness 后，在配置页点击“一键安装插件”。推荐 `link`，插件随本项目更新。需要移动项目目录时可选 `file` 安装独立副本。启动桌面版并点击“获取模型”，按供应商和模型名称选择。也可通过 `dsh.cmd` 或 JS / EXE 使用 ACP，但对话无法实时同步到桌面版，也不会按工作区自动分类。[配置步骤](docs/usage.md#deepseek-harness)
   - **CodeBuddy** 选择完整版 `bin/codebuddy` 并检查账号。路径保存在本机 `package.json`。
3. 在“常规与接入”点击“更新 Codex 接入”并重启 Codex。原来直接注册 `node.exe` 的用户也需要更新一次。之后更换公共 Node.js 只需保存并重启 MCP。

Codex、CLI 和配置工具共用本地 Node.js 设置。同一用户、配置文件及数据目录下，换版本或修改普通设置后仍能查询历史、等待和取消原任务。CodeBuddy 和 DSH 的自定义 JS 入口可各自指定专用 Node.js，留空沿用公共版本。[运行时选择与升级步骤](docs/usage.md#运行时选择与升级)

## 环境诊断与任务恢复

打开 `AgentBaton.pyw → 环境诊断`，点击“一键诊断”。默认只检查本机，验证 Codex 注册和 MCP 握手，检查运行时、后台任务、日志、助手入口及 DSH 插件。选中检查项可看详情或跳到对应设置。复制脱敏报告会排除路径、模型名、凭据和会话内容。

等待断线时先保留原 `run_id`。客户端会尝试重连，桌面插件可按原请求核对已保存的回复。需要人工复核时启动 DSH，再点击“复核中断任务”或运行 `.\baton.cmd recover`。恢复不会重新发送消息。详情见[故障处理](docs/usage.md#环境诊断与任务恢复)。

## 等待、审批和网页登录

- **升级后先检查接入。** 在“常规与接入”点“检测接入”，核对安装目录和 `tool_timeout_sec = 3600`。如需调整，点“更新 Codex 接入”并确认，然后重启 Codex。自动检测与更新需要 Python 3.11+。普通保存只修改本地 package.json。
- **数据与清理** 默认使用安装目录下的 `.agent-baton`。运行记录、密码、备份等可多选并移到 Windows 系统回收站。[详见说明](docs/usage.md#数据目录与清理)。
- **在“等待与汇报”选择模式。** 默认静默等待，建议 Codex 外层也一次等 59 分钟。定期汇报只使用 MCP 进度，自主监督允许主助手在指定间隔后按需只读检查，后台委派立即返回回执。客户端仍可能提前唤醒主助手。
- **默认等到本轮结束。** 在 Codex 中调用 `baton_send` 后，MCP 保持等待，收到结果后由主助手验收。超过单次等待时限时，主助手应立即用原 ID 调用 `baton_wait`，无需重发任务。显式传 `background: true` 可只拿回执，适合并行委派。
- **在各助手页设置权限。** CodeBuddy 支持六种权限模式，默认按规则请求批准。DSH 桌面模式的审批与提问在 Harness 内处理，MCP 继续等待。ACP 模式可设置本机审批弹窗。
- **状态窗口里的 run_id 是任务编号。** 临时密码模式请用自动打开的页面或 `baton_open` 登录。聊天中的普通链接不含密码。改固定密码前先结束任务并停止空闲服务，保存后重启 MCP，访问新服务的地址。取消任务不会重启服务。

## 可选的 Codex 技能

注册 MCP 后可以直接委派。等待规则放在 MCP 初始化说明和工具描述中，不依赖客户端选中技能。

如需在多个项目中复用更完整的操作说明，可在“常规与接入”点“安装或更新用户技能”。确认后仅复制 [SKILL.md](SKILL.md) 到 `~/.agents/skills/agent-baton/SKILL.md`。在技能选择器中选中 `agent-baton`，或在 Codex CLI 中使用 `$agent-baton`。只想临时使用时，可以直接要求 Codex 读取安装目录中的 SKILL.md。详见 [Codex 技能发现说明](https://learn.chatgpt.com/docs/build-skills)。

## 默认助手和模型选择

在 `AgentBaton.pyw → 委派路由` 中选择默认 CLI 与顺序。自动模式沿用旧配置，优先选择已启用的 CodeBuddy，其次是 DeepSeek Harness。也可以固定其中一个为首选。修改前请停止空闲宿主，保存后重启 MCP。

- **自动顺延默认关闭。** 打开后，未指定助手的新任务可以在发送前跳过未启用、启动失败、未登录或没有目标模型的助手。下一项可能使用其他账号及额度。显式指定助手、续聊或已经发送的请求均不会自动切换。
- **智能匹配默认开启。** 优先完整模型 ID，其次显示名称、忽略大小写与常见分隔符的匹配、关键词匹配。可切换为仅接受完整 ID。未指定模型时使用该助手的默认设置。
- **多个候选默认询问。** 也可选择“优先匹配的默认模型，否则询问”。没有匹配时报告原因，不擅自改用其他模型。

例如“请用 CodeBuddy 的 DeepSeek 检查项目”会限定 CodeBuddy。若有多个 DeepSeek 模型，Codex 应列出候选供你选择。只说“用 DeepSeek 检查项目”则按上述 CLI 设置选择。参见[返回状态与配置字段](docs/usage.md#委派设置)。

## 思考等级与上下文窗口

在各助手页面选择默认模型，再点“获取模型”或“查询模型”核对会话档位。思考等级与上下文均可留在 `default`，也可设为 `highest`、`lowest` 或指定具体值。长上下文和深度思考可能消耗更多额度。

> 使用 CodeBuddy 的 DeepSeek 模型，最高思考等级和最高上下文，只读检查当前项目。若有多个模型，先让我选择。

上面的要求对应 `model: "deepseek"`、`effort: "highest"`、`context_window: "highest"`。若用户指定 Max 档则传 `max`，指定 1M 则传 `1M`。模型标称上限无法证明当前已开启该窗口。无法验证时停止派发并返回原因。

```powershell
& 'D:\Agent Baton MCP\baton.cmd' models --harness codebuddy --details
& 'D:\Agent Baton MCP\baton.cmd' run --harness codebuddy --model deepseek-v4.1-flash --effort highest --context-window 1M --message "Review README only"
```

详见[会话档位与验证规则](docs/usage.md#会话档位)。

## 在当前 Codex 对话中按路径委派

配置好助手后，在**目标项目**的 Codex 对话里粘贴以下提示词，替换安装路径和任务即可。无需修改 Codex 全局配置、重启会话或单独安装技能。Codex 需要能读取安装目录、运行本机命令并访问目标项目。按路径读取 [SKILL.md](SKILL.md) 可以直接获得调用说明。仅提及目录名不保证客户端自动加载技能。

> 请读取 `D:\Agent Baton MCP\SKILL.md`，用同目录的 baton.cmd 委派 DeepSeek Harness，模型指定 deepseek-v4.1-flash。在当前项目只读检查启动流程并列出依据。等待结果，遇到审批通知我，最后由你核对结论。

> 请按 `D:\Agent Baton MCP\SKILL.md` 使用 CodeBuddy 的默认模型，给当前项目的路径解析函数补充边界测试。只修改测试文件，完成后由你运行测试并审核差异。

### 直接使用 PowerShell

在目标项目目录执行。安装目录只用于定位命令，任务默认在调用者当前目录执行。可用 `--cwd 'D:\projects\demo'` 显式指定项目。多行正文和特殊字符请用 UTF-8 标准输入。

```powershell
$baton = 'D:\Agent Baton MCP\baton.cmd'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
'只读检查项目入口并列出文件路径' | & $baton run --harness dsh --model deepseek-v4.1-flash --stdin
```

`run` 取得 run_id 后输出回执并阻塞等待一次。若只返回 model_ambiguous 或 model_not_found，则尚未发送任务。每行是一个 JSON 值。保存回执中的 `run_id`。遇到 `wait_timeout` 时只需继续等待，不要重复发送。命令执行成功后仍应检查任务的 `state`。运行 `& $baton --help` 查看参数。

| 命令 | 用法 |
| --- | --- |
| `send` | 同 run 的发送参数，仅返回回执。用 `--session-id` 续聊 |
| `wait --run-id ID` | 可重复传入多个 ID，任一任务结束或需要审批时返回。默认 240 秒，可用 `--timeout-ms` 调整 |
| `history --cwd .` | 检查当前项目最近委派，适合找回丢失的回执 |
| `models --harness dsh` | 查询模型。ACP 可能创建空会话 |
| `history --harness dsh --native-sessions` | 查询当前项目的桌面会话 ID，供 `--session-id` 续聊 |
| `open --run-id ID` | 仅 CodeBuddy 支持打开官方网页 |
| `cancel --run-id ID` | 请求取消，随后用 wait 核对终态 |

## 可选：为新 Codex CLI 会话临时加载 MCP

如需直接使用原生 MCP 工具，在目标项目目录中运行以下命令。它只影响新启动的 Codex CLI 进程。

```powershell
& 'C:\path\to\Agent Baton MCP\codex-baton.cmd'
```

可以这样向 Codex 发出请求：

> 用 baton_send 指定 harness 为 dsh，让 DeepSeek Harness 只读分析当前项目的目录结构，用 baton_wait 等待结果。需要审批时通知我，最后核对并总结。

后台宿主独立执行任务，等待超时后可继续等待。子 Agent 能直接修改真实项目文件，请只委派可信目录。每轮结束后仍需检查改动和测试结果。

更多用法见[使用指南](docs/usage.md)，包括六个 MCP 工具、模型与密码设置、桌面接入、取消和打包。架构参考 [dsh-baton](https://github.com/JialaoLiu/dsh-baton) 的独立宿主与 send/wait 机制。

## 项目结构

| 路径 | 用途 |
| --- | --- |
| `baton.cmd`、`SKILL.md` | 命令行入口和按路径委派说明 |
| `src/` | MCP 服务、命名管道、后台宿主与执行后端 |
| `plugins/agent-baton-dsh/` | DeepSeek Harness 桌面 Host 插件及本地通信协议 |
| `test/` | 离线测试与真实委派测试 |
| `docs/` | 使用指南、提交规范、阶段性调研和实测记录 |
| `AgentBaton.pyw` | Windows 配置工具启动入口 |
| `baton_settings/config.py` | 安装路径、配置读写、通用设置和等待参数校验 |
| `baton_settings/services/` | CodeBuddy、DSH、Codex 接入、运行环境与数据清理逻辑 |
| `baton_settings/ui/` | 窗口布局、主题、通用控件、页面调度和后台任务 |
| `baton_settings/ui/pages/` | 常规、数据、各助手、路由和等待页面 |
| `configure.ps1`、`pack.ps1` | 生成接入配置、构建源码包 |
| `runtime/`、`dist/` | 可选的开发测试环境和生成的分发包，Git 忽略 |

## 参与开发

**提交前请阅读[提交信息规范](docs/commit-message.md)。** 使用 Node.js 分别运行 `test/options.mjs`、`test/offline.mjs`、`test/routing.mjs`、`test/permissions.mjs`、`test/waiting.mjs`、`test/storage.mjs`、`test/dsh.mjs`、`test/desktop.mjs` 和 `test/desktop-plugin.mjs` 进行离线测试，使用 `python -m unittest discover -s test` 检查配置窗口、接入、技能安装和数据管理。`test/live.mjs` 和 `test/control.mjs` 会真正调用已登录的默认适配器。

另用 `node --test test/recovery.mjs` 验证回执丢失、任务复核和禁止重复发送。Windows 上可设置 `BATON_TEST_PRIMARY` 和 `BATON_TEST_NODE` 为两个版本的 node.exe 绝对路径，分别作为公共版本和专用版本，验证跨版本委派、等待、取消和服务切换。测试使用临时目录和本地模拟助手。

[桌面集成测试](docs/desktop.md)使用本机 Harness Host、临时 Profile 和本地模拟供应商，涵盖原生审批、用户提问、重连、取消和 MCP 静默等待。

本项目采用 [MIT 许可证](LICENSE)。
