# Agent Baton MCP

Agent Baton MCP 让 Windows 上的 Codex 把任务委派给其他编程助手。Codex 负责拆解任务和验收结果，子 Agent 在完整项目目录中沿用原生账号、模型和权限。用户可以在官方界面查看对话、跟进工具调用并续聊。

v0.1 仅接入 **CodeBuddy Code 完整版**，通过 HTTP ACP 与官方 Web UI 共享会话。WorkBuddy 和 TRAE CN 仍在调研。

## 快速开始

1. 准备 Windows、Codex CLI、带 Tkinter 的 Python 3.10+ 和 Node.js 22.15+。[CodeBuddy Code 完整包](https://www.codebuddy.cn/docs/cli/quickstart) 和 Node.js 可使用已有安装或任意目录的独立副本。**无需创建 `runtime/`，也无需 npm install。** 已验证 Node 22.23.4 和 CodeBuddy 2.188.1。
2. 双击 `AgentBaton.pyw`，在“常规与接入”选择 `node.exe`（已在 PATH 中可留空）。在“CodeBuddy Code”选择完整包的 `bin/codebuddy`，启用后检查登录状态并保存。路径保存在本机 `package.json`。也可[通过 PowerShell 配置](docs/usage.md#分发)。
3. 在要委派的项目目录中运行以下 PowerShell 命令，按实际安装位置替换路径。该命令仅为本次 Codex CLI 会话加载 MCP。

```powershell
& 'C:\path\to\Agent Baton MCP\codex-baton.cmd'
```

可以这样向 Codex 发出请求：

> 用 baton_send 让 CodeBuddy 只读分析当前项目的目录结构，用 baton_wait 等待结果。需要审批时通知我，最后核对并总结。

后台宿主独立执行任务，等待超时后可继续等待。子 Agent 能直接修改真实项目文件，请只委派可信目录。需要审批时，请本人在安装目录运行 `approve.cmd <run_id>` 核对操作。每轮结束后仍需检查改动和测试结果。

更多用法见[使用指南](docs/usage.md)，包括六个 MCP 工具、模型与密码设置、桌面接入、取消和打包。架构参考 [dsh-baton](https://github.com/JialaoLiu/dsh-baton) 的独立宿主与 send/wait 机制。

## 项目结构

| 路径 | 用途 |
| --- | --- |
| `src/` | MCP 服务、命名管道、后台宿主与 CodeBuddy 适配器 |
| `test/` | 离线测试与真实委派测试 |
| `docs/` | 使用指南、提交规范、阶段性调研和实测记录 |
| `AgentBaton.pyw` | 图形配置与账号管理 |
| `configure.ps1`、`pack.ps1` | 生成接入配置、构建源码包 |
| `runtime/`、`dist/` | 可选的开发测试环境和生成的分发包，Git 忽略 |

## 参与开发

**提交前请阅读[提交信息规范](docs/commit-message.md)。** 用所选 Node.js 执行 `node test/offline.mjs` 进行离线测试。真实委派测试会调用已登录的 CodeBuddy 服务。

本项目采用 [MIT 许可证](LICENSE)。
