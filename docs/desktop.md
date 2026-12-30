# DeepSeek Harness 桌面桥接

桌面模式将消息提交给运行中的 Harness 原生会话。用户在 Harness 内查看进度、回答问题和处理审批。Codex 默认静默等待，完成后根据摘要和实际项目改动验收。桥接插件没有批准、拒绝或代答接口。桌面原有的权限策略和第三方插件仍然生效。

## 首次启用

1. 启动一次 DeepSeek Harness 桌面版，确认模型可用。退出应用，包括系统托盘中的实例。
2. 打开 AgentBaton.pyw，在 DeepSeek Harness 页勾选启用并选择“桌面版 · 原生会话与审批（推荐）”。选择插件安装方式，点击“一键安装插件”。安装会直接更新桌面插件清单，独立于保存按钮。
3. 保持“自动启动桌面版”开启，点击“获取模型”。若安装位置特殊，可指定 DeepSeek Harness.exe 绝对路径。模型列表来自桌面 Host，不复制 API Key。模型 ID 含供应商前缀，建议从列表选择。默认模型留空、思考等级为 default 时沿用原生选择。
4. 保存配置并重启 MCP。若已有运行中任务，先等待它结束。切换到桌面后端不改变不同助手的优先级，指定 harness 为 dsh 可直接使用 DeepSeek。

**列表和桌面下拉菜单不同？** 查看默认模型旁的来源及查询结果提示。切换到桌面版后重新获取，列表按桌面供应商名称和自定义模型名称显示。保存时使用完整模型 ID。通过桌面安装目录里的 dsh.cmd 启动仍属于 ACP，使用独立配置。某些 DSH 版本还会把目录里缺少的 ACP 当前模型补到首位。若看不到桌面版选项，请确认打开的是包含桥接插件的新版 AgentBaton.pyw。

## 安装、更新与切换

| 安装方式 | 适用场景 | 更新插件 |
| --- | --- | --- |
| `link`（默认推荐） | 桌面版通过目录链接加载本项目中的插件。请保留项目原路径 | 原地更新项目后重启 Harness |
| `file` | 桌面版保存独立副本，可移动项目目录，也适合无法创建目录链接的环境 | 退出 Harness，点击“检查安装与连接”后手动选择“更新副本” |

点击 **检查安装与连接** 查看本地 MCP 和随附插件版本、实际安装目录与模式、清单启用状态、运行中插件版本、协议及历史复核能力。检查只读取配置和发送本地握手，不启动应用或模型。桌面关闭时显示未连接属于正常情况。若已启用却无法连接，请确认桌面组件开关、插件目录、协议版本和 DSH_HOME。

先结束任务、完全退出 Harness，再检查一次。桥接在线或握手异常时禁止从配置工具和命令行改动插件。插件已停用时无法通过握手判断桌面是否退出，请同时检查系统托盘。

- **启用 / 停用** 只改桌面加载清单，保留已安装文件。插件自身的组件开关仍由 Harness 管理。
- **更新副本** 仅在 file 内容与随附插件不同时可用。仅替换通过校验的受管副本，保留启用状态。不会联网下载或定时更新。
- **改绑到本目录** 适用于旧项目移动或切换到另一套安装。仅在清单与实际链接均指向相同的旧 `plugins/agent-baton-dsh` 时可用，包括旧目录已移动的情况。确认两个路径后只替换目录链接并更新登记，保留原项目和启用状态。若两处不一致，请先人工核对。
- **一键安装插件** 用于首次安装、修复缺失的受管文件或切换模式。该操作会启用插件。**卸载** 移除登记和受管文件，保留原项目和会话。

修改后重新启动桌面，点击“检查安装与连接”。移动项目后还需更新 Codex 的 MCP 路径。桌面模式需要已启用且可连接的插件，ACP 模式独立运行。

也可以用同一 Windows 用户在项目根目录执行以下命令。安装和卸载前均需退出 Harness。

```powershell
node src/desktop-plugin.mjs install link
node src/desktop-plugin.mjs install file
node src/desktop-plugin.mjs status
node src/desktop-plugin.mjs report
node src/desktop-plugin.mjs disable
node src/desktop-plugin.mjs enable
node src/desktop-plugin.mjs update
node src/desktop-plugin.mjs rebind "D:\旧安装\plugins\agent-baton-dsh"
node src/desktop-plugin.mjs uninstall
```

按需选择单条命令。install 省略模式时沿用 `link`。status 检查本目录的安装，report 返回包含实时连接的 JSON。rebind 的参数须与实际原链接相符。默认 DSH_HOME 为用户目录下的 `.dsh`。修改前，安装程序在 `agent-baton/backups` 备份 `profiles/desktop/package.json`。重复安装相同内容不会重复备份。

- `link` 在桌面 Profile 的 `node_modules/@local/agent-baton-dsh` 创建指向本项目 `plugins/agent-baton-dsh` 的目录链接。
- `file` 在桌面 Profile 保存 `file:./.agent-baton-dsh` 本地依赖，并把发行包中的插件文件复制到 `node_modules/@local/agent-baton-dsh`。切换或卸载时会移除受管副本。若发现其他来源的同名插件或副本被手动修改，安装程序会停止并提示检查。

安装不会改动桌面 Profile 的 `cordis.patch.yml`、官方安装文件或凭据。只从可信目录安装插件。卸载保留备份和本地通信密钥。

## 配置与使用

| baton.dsh 字段 | 含义 |
| --- | --- |
| backend | 新配置默认选择 desktop。已有 DSH 配置若缺少此字段，沿用 acp |
| desktop.exe | 桌面程序绝对路径，留空查找用户 Programs 和系统 Program Files |
| desktop.autoLaunch | 默认 true，关闭后只允许连接运行中的插件 |
| desktop.connectTimeoutMs | 默认 60000，启动等待范围为 1 到 120 秒 |
| desktop.defaultModel、desktop.defaultEffort | 桌面新会话的偏好。续聊默认沿用当前会话 |
| entry、nodePath、defaultModel、defaultEffort、approvalDialog | ACP 独立设置 |

```powershell
.\baton.cmd models --harness dsh --details
.\baton.cmd history --harness dsh --native-sessions --cwd D:\Project
'只读检查项目结构' | .\baton.cmd run --harness dsh --cwd D:\Project --stdin
'继续核对结论' | .\baton.cmd run --harness dsh --cwd D:\Project --session-id '已有会话ID' --stdin
```

用实际路径和 ID 替换示例。MCP 仍提供原有六个工具。baton_history 默认仅查询 Baton 任务，指定 native_sessions=true、harness=dsh 和绝对 cwd 时查询该工作区最近至多 100 个未归档原生会话。会话标题可能为空。列表和模型查询不提交消息。桌面侧栏需要手动选中目标项目和会话，不保证自动跳转。

不同项目及不同会话可并行，同一会话有活动时拒绝追加委派。不要同时从 ACP 操作运行中的桌面会话。文件冲突仍由委派方协调。桌面版选模使用当前 Agent 的 model.select，避免写回全局默认。上下文窗口不允许手动切换。Baton 默认返回本轮末条助手回复的末 4000 个字符和工具统计。v0.9.6 起可按需读取更长回复，并从匹配轮次的事件提取模型来源和可用的差异路径。具体限制见[委派结果与验收](usage.md#委派结果与验收)。

## 等待和故障处理

- 插件以已提交的事件和 run_id 对应的原生 requestId 识别本轮结果。消息被接收后继续等到 turn/end。审批和普通提问期间保持 running。开启进度汇报时可看到 awaiting_approval 或 awaiting_user。等待超时继续用原 run_id 调用 baton_wait。
- 取消针对仍属于该委派的当前会话轮次。收到 cancel_requested 后继续等待终态。检测到用户另外输入时，插件拒绝代为停止，需在桌面确认。取消并不撤销已执行的操作。
- 管道暂时中断后会尝试重连。同一用户、配置文件和数据目录下重启 Baton 宿主时，即使更换了 Node.js，也会根据日志和仍存活的桌面会话恢复等待。观察和取消不会自动拉起已退出的桌面版。
- v0.9.4 插件可在原 Agent 已退出后通过 `sessionQuery.readSession` 只读核对桌面历史。先确认工作区、会话 ID、目录和归档状态，再按请求编号和对应轮次识别结束事件。不会激活冷会话或恢复输入队列。无法确认时保留 interrupted。启动桌面并启用插件后，可再次等待原任务或在“环境诊断”复核中断任务。不要自动重发。
- 自动启动超时请检查插件注册、首次设置和桌面启动错误。确认两个进程的 DSH_HOME 相同。命名管道受 Windows 账户和进程沙箱限制。若显示无权访问，请检查 MCP 接入环境。不要向其他用户开放管道或共享密钥。
- 插件通过本机命名管道提供有限的会话方法。双方使用 DSH_HOME 下 agent-baton/ipc.key 进行随机质询和消息认证。能够读取该文件的进程拥有桥接访问能力。Baton 的任务记录含项目路径、模型和回复摘要，按敏感数据管理。

## 开发验证

在项目根目录运行离线测试和可选的真实 Host 集成测试。集成测试需要安装桌面版，并允许创建临时目录链接、命名管道和本机回环服务。

```powershell
node --test test/desktop.mjs test/desktop-plugin.mjs
node test/desktop-live.mjs "$env:LOCALAPPDATA\Programs\DeepSeek Harness" link
node test/desktop-live.mjs "$env:LOCALAPPDATA\Programs\DeepSeek Harness" file
```

本次实测为 Windows x64、Harness 0.4.0-rc.1。桥接使用内部服务，升级 Harness 后应复测。集成测试以独立 DSH_HOME 启动安装包自带的 Desktop Host，本机模拟供应商产生回复和工具请求。测试覆盖插件安装卸载、选模、续聊、并发、跨目录拒绝、Baton 宿主重启、原生审批与提问等待、取消和 MCP 前台结果。不使用日常账号完成推理，也不操作桌面审批按钮。界面验收需另行确认侧栏选中、流式显示、用户批准或拒绝后的完整交互。
