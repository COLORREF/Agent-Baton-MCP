# WorkBuddy 内置 CLI 与会话可见性实测

2026-12-17，Windows，WorkBuddy 5.13.1，内置 CLI 2.185.0，独立 CodeBuddy Code 2.188.1。下文只记录本轮现象，不包含账号、会话标识和个人路径。

## 调用与登录

通过 Node.js 启动 WorkBuddy 安装目录下对应版本的 `resources/app.asar.unpacked/cli/bin/codebuddy`。子进程设置 `CODEBUDDY_FORCE_LITE_WB_BUNDLE=1`。本次成功路径使用 `-p --output-format stream-json --include-partial-messages`，从标准输入发送消息，使用独立的新会话 ID。未注入 API Key。测试只要求文本回复，没有验证真实开发工具权限。

配置工具临时启动带密码的本机回环服务，通过 `/api/v1/auth/account/status` 检查内置 CLI。未登录时用户可选择站点并通过 login 接口发起浏览器授权。已登录时按钮不会重复授权。退出前提示用户确认、检查当前宿主有无活动任务，调用 logout 后复核状态。此处的状态只代表 CLI 接口报告的结果。

| 条件 | 观察 |
| --- | --- |
| 原 CLI 报告已登录 | 默认调用和显式指定 DeepSeek 均曾返回认证错误。开启桌面端未解决 |
| 用户退出内置 CLI | 桌面端重启后仍可对话。CLI 在默认目录和指定 .workbuddy 时均报告未登录，DeepSeek 均失败 |
| 用户经内置 CLI 重新授权 | 两种目录均报告已登录，默认模型和指定模型各成功一次，共四次 |

默认模型初始化标识为 `hy4flash-free`，响应标识为 `hy4-flash-free`。显式模型 `deepseek-v4.1-flash` 的初始化与响应标识一致。失败时进程也可返回 0，需检查 result 的 subtype、is_error 和实际正文。重新登录前失败的根因、凭据存储与额度归属均未确定。成功测试期间桌面端在运行，尚未验证重新授权后关闭桌面端的情形。

## 会话可见性

配置目录决定本轮 JSONL 写入哪个 projects 目录，工作目录决定项目分组。直接运行默认写入 `~/.codebuddy`，显式设置 `CODEBUDDY_CONFIG_DIR` 为 `~/.workbuddy` 后写入后者。切换目录本身没有修复认证。

独立完整版 Web UI 在 MCP 项目目录启动时只显示该项目的五条失败提问。按原路径重建两个空临时目录后，分别启动使用默认配置的 Web UI，每个页面只显示对应项目的一条历史会话。无需恢复原项目文件。未单独验证完整版 Web UI 指向 .workbuddy 的情况。

用户在 WorkBuddy 桌面端重启后也未看到测试记录。当时成功测试的临时工作目录已删除，重建目录后只核对了完整版网页。仍需用持续存在的项目目录复测桌面展示、工具调用可见性、续聊和人工介入。

## MCP 适配器验证

现已通过内置 CLI 的 `--serve` 和 HTTP ACP 完成委派。图形配置的模型查询使用临时服务和 `--no-session-persistence`。测试返回 22 个模型，原生当前 ID 为 `fast-model`。这与早先 `-p` 的模型标识不同，以各次查询为准。显式选择 `deepseek-v4.1-flash` 收到预期回复。真实测试覆盖等待超时、MCP 断开重连、续聊、取消、收到权限请求和拒绝审批。未登录、账号接口正常但委派认证失败的错误分支由模拟服务验证，未退出真实账号。
