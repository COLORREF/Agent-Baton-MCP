# Agent Baton MCP

Agent Baton MCP 让 Windows 上的 Codex 把任务委派给其他编程助手。Codex 负责拆解任务和验收结果，子 Agent 在完整项目目录中沿用原生账号、模型和权限。通过独立宿主和 HTTP ACP，Codex 可在任务结束或需要人工审批时收到结果。

| 适配器 | 所需软件 | 查看结果 |
| --- | --- | --- |
| `workbuddy` | WorkBuddy 桌面版自带的精简 CLI | `baton_wait`，暂不支持桌面会话同步 |
| `codebuddy` | [CodeBuddy Code 完整版](https://www.codebuddy.cn/docs/cli/quickstart) | `baton_wait` 或官方 Web UI，可在网页续聊 |

## 快速开始

1. 准备 Windows、Codex CLI、Node.js 22.15+ 和带 Tkinter 的 Python 3.10+。两种适配器任选其一，无需创建 `runtime/` 或执行 npm install。
2. 打开 `AgentBaton.pyw`，在“常规与接入”选择 `node.exe`（PATH 中已有可留空），按需启用适配器并保存。
   - **WorkBuddy** 选择 `WorkBuddy.exe`，确认 CLI 配置目录并刷新状态。未登录时点“内置 CLI 登录”。若显示已登录但调用提示认证失败，请先退出内置 CLI 账号再重新登录。无需另装 CodeBuddy。
   - **CodeBuddy** 选择完整版 `bin/codebuddy` 并检查账号。路径保存在本机 `package.json`。
3. 在要委派的项目目录中运行以下 PowerShell 命令，按实际安装位置替换路径。该命令仅为本次 Codex CLI 会话加载 MCP。

```powershell
& 'C:\path\to\Agent Baton MCP\codex-baton.cmd'
```

可以这样向 Codex 发出请求：

> 用 baton_send 指定 harness 为 workbuddy，让 WorkBuddy 只读分析当前项目的目录结构，用 baton_wait 等待结果。需要审批时通知我，最后核对并总结。

两者都启用时，新会话默认使用 CodeBuddy。仅启用 WorkBuddy 时可省略 `harness`。后台宿主独立执行任务，等待超时后可继续等待。子 Agent 能直接修改真实项目文件，请只委派可信目录。需要审批时，请本人在安装目录运行 `approve.cmd <run_id>` 核对操作。每轮结束后仍需检查改动和测试结果。

更多用法见[使用指南](docs/usage.md)，包括六个 MCP 工具、模型与密码设置、桌面接入、取消和打包。架构参考 [dsh-baton](https://github.com/JialaoLiu/dsh-baton) 的独立宿主与 send/wait 机制。

## 项目结构

| 路径 | 用途 |
| --- | --- |
| `src/` | MCP 服务、命名管道、后台宿主与 两个 CLI 适配器 |
| `test/` | 离线测试与真实委派测试 |
| `docs/` | 使用指南、提交规范、阶段性调研和实测记录 |
| `AgentBaton.pyw` | 图形配置与账号管理 |
| `configure.ps1`、`pack.ps1` | 生成接入配置、构建源码包 |
| `runtime/`、`dist/` | 可选的开发测试环境和生成的分发包，Git 忽略 |

## 参与开发

**提交前请阅读[提交信息规范](docs/commit-message.md)。** 使用 Node.js 分别运行 `test/offline.mjs` 和 `test/workbuddy.mjs` 进行离线测试。`test/live.mjs` 和 `test/control.mjs` 会真正调用已登录的默认适配器。

本项目采用 [MIT 许可证](LICENSE)。
