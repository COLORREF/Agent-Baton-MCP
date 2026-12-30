# Agent Baton MCP 使用指南

## 图形配置

在 Windows 双击同目录的 **AgentBaton.pyw**，或执行 `python AgentBaton.pyw`。需要带 Tkinter 的 Python 3.10+，无需 pip 安装。首次打开会从 package.example.json 创建缺失的 package.json。窗口固定编辑同目录 package.json，保留其他字段。自定义 BATON_CONFIG 路径不受此窗口管理。

1. 在“常规与接入”里可停止旧配置的空闲服务、选择 node.exe、检测和复制 Codex TOML。仅在点击“更新 Codex 接入”并确认后写入用户配置。
2. 在“CodeBuddy Code”勾选启用，选择完整包的 bin/codebuddy。已启用时打开窗口自动检测账号，显示登录状态和昵称。选择中国站或国际站后点击“登录”，通过默认浏览器授权，无需打开终端或信任目录。已有登录不会重复授权。账号操作通过临时本机服务完成，不提交对话。授权成功后自动获取模型，模型查询使用 ACP 的 --no-session-persistence 参数。取消等待不会撤销已完成的授权。
3. 可选填默认模型、切换控制台和网页开关、选择网页密码来源。“固定密码（JSON）”将网页密码明文写入 package.json 的 baton.codebuddy.password，界面默认遮挡，可点击显示。使用独立随机密码，请勿提交或分享带密码的文件。pack.ps1 将分发包中的该字段置空。选择“密码文件”时只保存路径，新建文件会立即在界面所选数据目录的 credentials 下写入明文，取消编辑不会删除该文件。使用环境变量时仅填变量名。
4. 保存后重启 MCP。检测到外部编辑会拒绝覆盖。停止服务使用项目内置 IPC 客户端。环境诊断会调用当前安装目录的统一启动脚本测试 MCP 握手。
5. “退出账号”需确认，先停止当前配置的空闲服务，再通过临时本机 CodeBuddy 服务执行官方退出操作并复核状态。有进行中的任务时拒绝退出。“切换账号”在退出后发起浏览器授权，请在官方页面选择其他账号。此操作影响共享同一份 CLI 登录状态的窗口，不保存多个账号的凭据。若版本不支持账号接口，可在官方终端使用 /logout。

获取模型只更新可选列表和显示名称。配置工具按实际模型 ID 判断是否有改动。选择其他模型后再选回原模型，若无其他编辑，可以直接关闭窗口。

### 配置工具结构

升级时请一同复制根目录的 `AgentBaton.pyw` 和完整的 `baton_settings/` 包，保留本机 `package.json`。配置、运行时和默认数据目录仍以安装根目录为准。

- 修改配色、字体和复选框图标时编辑 `ui/theme.py`，通用控件和换行规则在 `ui/widgets.py`，窗口导航和滚动布局在 `ui/window.py`。
- `ui/app.py` 负责加载与保存和派发后台任务。各页的 `load` 读取配置，`snapshot` 只返回需要保存的字段，`apply` 将校验后的值写到配置副本。模型标签、查询结果和临时按钮状态不参与未保存判断。
- `config.py` 和 `services/` 不依赖 Tk。文件读写、参数校验、账号操作、模型查询和插件管理可以独立测试。
- 新增助手时，在 `services/` 中实现调用逻辑，在 `ui/pages/` 中新增带有 `key`、`title` 和上述三个方法的页面类，注册到 `ui/pages/__init__.py` 的 `ADAPTERS`。同步添加对应 MCP 运行适配器和 `package.example.json` 分发默认值。

## 运行时选择与升级

Codex 和批处理命令共用 `src/node.cmd`。它通过 Windows PowerShell 运行 `src/resolve-node.ps1` 查找 node.exe，再由 Node.js 直接处理标准输入和输出。配置工具按相同顺序解析路径，公共版本需要 Node.js 22.15 或更高。

| 用途 | Node.js 选择顺序 |
|---|---|
| MCP、后台宿主、命令行和配置工具 | `BATON_NODE` 环境变量 → `baton.nodePath` → 安装目录 `runtime/node.exe` → PATH |
| CodeBuddy 的账号操作、模型查询和任务 | `baton.codebuddy.nodePath` → 公共版本 |
| DSH 自定义 JS 入口 | `baton.dsh.nodePath` → 公共版本 |
| DSH 桌面版、dsh.cmd、原生 EXE | 各自管理运行环境 |

例如公共版本可选 Node.js 22，CodeBuddy 单独选 26。专用路径留空即恢复继承。显式路径失效时请重新选择或清空。若不同进程的 PATH 有差异，建议在“常规与接入”填写绝对路径，并确认没有单独设置 `BATON_NODE` 或 `BATON_CONFIG`。

从 v0.9.2 或更早版本升级时，请按以下顺序操作。

1. 先处理旧任务并停止旧版空闲服务。原地更新程序并保留本机 package.json、运行时和数据目录。
2. 保留原配置，运行一次 `.\baton.cmd history`。若之前 Codex 固定了另一份 Node.js，建议首次查询就使用旧路径执行 `& 'D:\旧版\node.exe' .\src\cli.mjs history`。宿主启动时按旧版用户、配置文件路径、配置内容和已知 Node.js 路径匹配记录，按 run_id 合并已结束的任务，保留旧文件。无法确认归属的记录和旧进程中的任务保持原状。查询完运行 `.\stop.cmd` 关闭空闲宿主。
3. 在“常规与接入”点击“检测接入”。旧版直连需点击“更新 Codex 接入”并确认一次，再重启 Codex。普通保存不会修改 Codex 注册。以后更换 Node.js 无需重写 TOML。
4. 保存设置后重启 MCP。旧任务仍可等待、审批或取消。新配置发起委派、模型查询、原生会话查询或打开网页时，若旧宿主仍有任务，请先处理原任务。空闲时会在执行请求前替换旧宿主。请求已交给助手后不会因断线自动重发。

## 环境诊断与任务恢复

“环境诊断”使用已保存的设置。默认只读检查当前安装，启动本地 MCP 做初始化和工具枚举，不执行 Codex 配置文件中的外部命令，不启动 Baton 后台、助手或桌面应用，不调用模型。Codex 注册检查读取磁盘配置，不能证明已打开的 Codex 进程已加载这些设置。

- **查看检查项。** 区分配置中的公共 Node.js、后台正在使用的版本、当前活动及待审批任务、日志中断记录、助手入口和桌面插件来源。链接目标、模型名与路径只显示在本机。插件注册、启用和实际桥接连接分别检查。未运行的空闲后台是正常情况。
- **复制脱敏报告。** 只复制预设状态、处理建议、数量和版本号。排除本机路径、凭据、原始错误、会话正文、任务编号及自定义模型名。
- **附加查询。** 勾选后可能联网，使用 CodeBuddy 临时服务查询账号及模型，读取已连接的 DSH 桌面模型目录。不会发送对话或自动拉起桌面版。DSH ACP 查询可能创建空会话，请在 DSH 设置页按需获取。
- **处理异常。** 选中一行跳转至相关设置。更新 Codex 接入需要另行确认。诊断不会自动更改注册、安装插件、停止服务或删除数据。

| 情况 | 处理方式 |
|---|---|
| Codex 或 MCP 重启 | 用 `baton_history` 找到原任务，再用 `baton_wait` 继续。历史保留最近 20 条以及更早的活动任务 |
| 等待时后台退出 | 客户端尝试重连，宿主根据同一数据目录的任务日志恢复。等待与普通历史查询可重试，发送、审批和取消均不自动重放 |
| 发送回执丢失 | 优先核对提示中的原请求编号，若无对应记录再检查原生会话和文件。不要根据一次超时判定消息未送达 |
| DSH 桌面连接中断 | 等待期间尝试重连。若已返回 interrupted，请先启动桌面并启用新版插件，再对原编号调用 wait |
| 多条任务中断 | 点击“复核中断任务”并确认，或运行 `.\baton.cmd recover`。会连接或启动 Baton 后台，恢复日志中的已有等待，并核对最近 10 条可复核的桌面任务。更早的任务可用原编号单独等待 |
| ACP 进程已退出、原请求不存在或历史不完整 | 保留 interrupted 状态，不猜测成功、不代为审批、不重发。检查原生会话和实际文件，再决定是否续聊 |

恢复只确认原任务的执行状态，不能撤销副作用。桌面历史中的 `receipt_source=desktop_history` 表示结果来自已经保存的事件。桌面进程退出前未完成的计算无法通过读取历史继续运行。

## 任务管理

在配置窗口的“委派 → 任务管理”查看已保存配置对应的后台和本地历史。进行中的任务排在前面，可输入项目路径、任务编号或会话编号片段，再按助手和状态筛选。选中任务可查看完整目录、模型、错误和回复摘要，复制编号用于等待、复核或续聊。旧记录没有开始时间时不估算耗时。

页面可见时约每 3.5 秒读取一次本地记录，可关闭自动刷新。查询不启动服务、不延长空闲时间、不访问助手，也不会向 Codex 发送进度。后台离线或旧版本无法确认归属时，未结束的记录显示“待核对”。只有当前后台确认仍在执行的任务可以请求取消，需单独确认。取消不会回滚已有改动，最终状态以助手回执为准。桌面审批在 DSH 内处理。

## 数据目录与清理

默认在 MCP 安装目录的 `.agent-baton` 中保存数据。指定 BATON_CONFIG 时运行时以配置文件所在目录为准。安装目录需可写。也可在“数据与清理”选择专用本机目录，或运行 `.\configure.ps1 -DataDir 'D:\BatonData'`，留空恢复默认。请勿将数据目录分享、提交或覆盖。

`hosts/` 下的通信密钥和历史按当前用户、配置文件路径及数据目录隔离。更换 Node.js 或编辑同一文件的其他设置会沿用原任务记录。切换账号后也请留意旧任务摘要，需隔离历史时使用不同配置文件或数据目录。`cli-setup/` 用于登录与查询，`credentials/` 保存用户新建的密码文件。待审批时的 `pending-*` 在安装目录的默认数据文件夹临时保存，便于更改配置后定位旧任务。

升级不会自动搬迁或清理用户目录。勾选“查看用户目录中的旧数据”可管理 `%USERPROFILE%\.agent-baton`。切换前请先结束任务并停止空闲宿主。若要沿用原数据位置，可将其设为自定义目录。不同配置文件的历史仍相互隔离。

“数据记录”统一列出宿主、密码、备份、查询目录和旧版回收项。按 Ctrl 多选，确认后调用 Windows 系统回收站，恢复请使用资源管理器。清理立即生效，删除密码文件可能影响登录。正在运行的宿主、无法验证的链接和发生变动的记录不处理。自定义目录只识别约定的子目录和审批标记。

## DeepSeek Harness

安装[官方 DSH](https://github.com/deepseek-ai/deepseek-harness)并在助手页启用。新配置默认选择桌面版，升级保留已保存的启动方式。两种后端各自保存默认模型和思考等级。

**桌面版（推荐）** 在桌面版实时查看对话，按工作区归类。完全退出 Harness 后，选择 `link`（推荐，链接到本项目）或 `file`（独立副本，可手动更新），点击“一键安装插件”。启动桌面后点击“检查安装与连接”查看版本、来源和握手，再点击“获取模型”确认供应商。保存配置并重启 MCP。模型留空时沿用桌面选择，审批和提问请在 Harness 中处理。启用、停用、更新副本、改绑目录和卸载见[桌面桥接指南](desktop.md)。

**ACP** 提供三种入口。它们都可以指定执行目录，但无法将对话实时同步到桌面版，也不会按桌面工作区自动分类。重启桌面版后，历史对话可能出现在“未分组”中。

- **自动检测 dsh.cmd**（`entry` 留空）依次检查当前用户的 LocalAppData\\Programs 和系统 Program Files 下的 DeepSeek Harness 安装目录，使用 `resources/runtime/cli/bin/dsh.cmd`。
- **指定 dsh.cmd** 适合安装在其他位置的桌面版。启动器使用桌面版自带的 Electron 和运行环境，无需设置 DSH 专用 Node.js。
- **自定义 JS / EXE** 选择 `node_modules/@deepseek-ai/dsh/lib/bin.js` 或原生 `dsh.exe`。JS 默认沿用 MCP 的 Node.js，亦可指定 `baton.dsh.nodePath`。旧版已保存的自定义路径继续有效。

点击“获取模型”查询当前入口的实际 ACP 目录，按供应商与模型名称选择。保存的是 ACP 给出的完整模型值，留空沿用原生设置。查询可能创建空会话，不发送推理消息。这三种入口均使用 ACP 配置。若桌面可见的自定义供应商没有列出，请检查 DSH 的 ACP 配置、对应的凭据引用及启动 Codex 的环境。更新后重新查询，已运行的宿主请先停止并重启。

以 `--profile acp` 启动[官方 ACP 服务](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/acp/acp/README.md)。使用 `baton_models` 查询完整模型值，默认模型留空时沿用 DSH 设置。支持 `reasoning_effort`，按实际返回档位验证。ACP 不提供上下文大小和权限模式切换，审批由本机用户逐项处理。DSH 无 baton_open 和网页密码设置。

```powershell
.\baton.cmd models --harness dsh --details
'只读分析项目结构' | .\baton.cmd run --harness dsh --effort highest --stdin
```

参考 [dsh-baton](https://github.com/JialaoLiu/dsh-baton) 的发送和等待设计。通过 `baton_send` 指定 `harness` 为 `dsh`，超时用原任务编号继续 `baton_wait`。续聊传回原目录和 session_id，ACP 宿主重启后通过 session/resume 恢复。桌面模式下可用 `baton_history` 指定 `harness=dsh`、`cwd` 和 `native_sessions=true` 查询原生会话。取消使用 baton_cancel。

## 委派等待与 Codex 接入

“等待与汇报”对应 `baton.waiting`，保存后重启 MCP。以下策略适用于 MCP，命令行仍区分 run、send 和 wait。

默认选中“静默等待”。如果客户端把请求包装在 Codex 的执行单元中，外层可能先返回 `Script running`。这时原请求仍在进行，主助手应继续等同一个 `cell_id`。仅当 MCP 返回 `wait_timeout` 后才按 `next` 决定是否再调用 `baton_wait`。外层的 `yield_time_ms` 不属于 MCP 参数。

静默模式默认建议外层一次等 3540000 毫秒。定期汇报和自主监督模式会缩短到用户设置的间隔。关闭自动续等时，建议值也会受单段等待时间限制。客户端可能自行限制等待长度或要求中途更新，MCP 无法强制主助手休眠。

| 设置 | 默认值 | 效果 |
|---|---|---|
| background | false | 默认前台等待，开启后只返回回执。调用时可显式覆盖 |
| minutes | 59 | 每段阻塞等待 1–59 分钟 |
| autoRenew | true | 短段超时在同一次工具调用内续等。关闭时，段超时提示主助手报告未完成并等待指示 |
| progressMinutes | 0 | 默认不轮询。设为 1–59 后按间隔返回运行阶段、工具启动次数和待审批数，主助手可汇报后续等 |
| supervise | false | 定期汇报只使用 MCP 返回的进度。启用自主监督后，主助手可在间隔结束时按需只读核实。未指定有效间隔时默认 10 分钟 |
| duringApproval | true | 弹窗期间保持等待，历史显示 awaiting_dialog。关闭后弹窗出现即返回 needs_input |

单次 MCP 调用上限为 59 分钟，包含派发准备时间。显式 timeout_ms 可缩短调用。达到调用边界或汇报间隔后，开启续等时主助手应立即用原 run_ids 再调用 baton_wait。MCP 无法在客户端已结束对话后自行恢复。弹窗启动后 15 秒内未报告可见时，回退到命令行审批。

接入检测读取 CODEX_HOME 下的 config.toml，默认路径为 ~/.codex/config.toml。它核对磁盘注册参数，无法确认已运行进程是否重新加载。自动检测和更新需要 Python 3.11+。更新会沿用已注册的 agent-baton 或 agent_baton，替换 command、args 和 tool_timeout_sec，保留 enabled、cwd 和其他配置。两个名称同时存在时请先手动合并。已有文件在同目录备份为 config.toml.agent-baton.bak，备份也请按敏感文件保管。自定义启动参数请先核对后再确认。

### 技能与接入的区别

“更新 Codex 接入”注册 MCP 工具。“安装或更新用户技能”将独立的 `SKILL.md` 复制到用户技能目录，供不同项目选用。两者分别确认，普通保存不会安装技能。更新已有技能会保留上一份 `SKILL.md.agent-baton.bak`。如果只需一个项目发现技能，可将文件放到项目的 `.agents/skills/agent-baton/SKILL.md`，避免同时安装同名副本。

Codex 选中技能后才读取正文。MCP 启动时通过 `initialize.instructions` 提供等待规则，`baton_send` 和 `baton_wait` 的描述也包含这些规则。无需额外调用工具获取技能。技能副本不包含命令行程序，使用 CLI 时仍需指向实际安装目录。

## 委派设置

“委派路由”设置助手顺序。权限和弹窗在各助手页配置。命令行和 MCP 共用这些规则。

- `baton.codebuddy.permissionMode` 控制 CodeBuddy 新会话。默认 `default` 使用常规权限，`acceptEdits` 自动允许编辑，`auto` 交给 CodeBuddy 自动审查。自动审查可能放行命令或写入文件，仅在可信项目启用。实际行为取决于版本、账号和原生策略，详见[权限模式](https://www.codebuddy.cn/docs/cli/permission-modes)。`plan` 用于只读规划，`dontAsk` 拒绝需要询问的操作，`bypassPermissions` 跳过常规审批，风险较高。MCP 调用方不能逐次更改权限模式。
- `baton.codebuddy.approvalDialog` 和 `baton.dsh.approvalDialog` 分别控制 CodeBuddy 和 DSH ACP 的本地审批。Windows 默认开启，宿主按顺序显示操作详情，每次选择只对当前请求生效。弹窗期间 MCP 继续等待。关闭弹窗、选择改用命令行、关闭该选项或弹窗不可用时，主助手会收到 `needs_input` 和备用命令。
- 以下路由选项位于 `baton.routing`。

| 字段 | 取值和行为 |
| --- | --- |
| `priority` | 默认 `[]` 按已启用的 CodeBuddy、DeepSeek Harness 排列。指定 `["dsh","codebuddy"]` 时，首项就是默认 CLI，即使它已禁用也遵循顺延开关 |
| `autoFallback` | 默认 `false`。开启后，无指定助手且无会话 ID 时，发送前的启动、账号检查或模型选择失败可尝试下一项。模型查询也遵循助手顺序。切换可能使用不同的账号、额度与本地配置 |
| `modelMatch` | 默认 `smart`，依次匹配完整 ID、完整显示名称、规范化名称或 ID、关键词。空格分隔的关键词须在同一名称或 ID 内全部命中。`exact` 仅接受完整 ID |
| `ambiguousModel` | 默认 `ask`。`prefer_default` 只在候选包含默认 ID 时选用，否则询问。续聊以当前会话模型为准 |

显式指定助手时，不可用就报告原因。已有会话不跨助手顺延，已发出的请求不因超时、审批、认证错误或其他故障重发。若全部 CLI 禁用，请在配置工具中启用并保存，重启 MCP。

模型匹配在各助手内部进行。配置中保存的默认模型使用精确 ID。新任务未指定模型时优先使用配置值，否则使用原生模型。比如输入 `deepseek` 可能同时命中官方和自定义模型，输入 `deepseek flash max` 可缩小候选范围。歧义不会触发顺延。

- 返回 `model_ambiguous` 时，向用户列出 candidates。确认后使用返回的 harness 和选定模型 ID 再调用 send。
- 返回 `model_not_found` 时，查看 requested_model、available_count 和 skipped，按需查询模型。不要自动降级。
- 以上状态没有 run_id，不调用 wait。为获取模型列表，ACP 可能创建空会话，未提交任务正文。成功回执的 skipped 记录顺延原因。

## 本机使用

1. 在需要委派的项目中打开 PowerShell，执行下列命令。此命令仅对当前新开的 Codex CLI 进程生效，不修改全局注册表、PATH 或 Codex 用户配置。

   ```powershell
   & 'C:\path\to\Agent Baton MCP\codex-baton.cmd'
   ```

2. 将路径换成本机解包目录。可用以下请求验证。

   > 通过 agent_baton 的 baton_send 让 CodeBuddy 在当前项目绝对目录中只读分析目录结构，禁止修改和执行命令。用 baton_wait 阻塞等待，有审批时通知我，完成后总结。

3. 仅 CodeBuddy 完整版的新会话在首个工具、审批、正文或结束事件到达时尝试用默认浏览器打开官方 Web UI。已有会话追加不会反复打开网页。网页显示同一项目的会话，必要时刷新并在侧栏选择目标对话。baton_open 可重开服务页面，不保证精确跳转。网页与 ACP 都可以在相同会话中继续输入，避免两端同时提交。可见界面是 CodeBuddy 官方网页。
4. 也可运行 `.\configure.ps1` 查看本机 TOML。command 指向系统 cmd.exe，args 调用安装目录的 src/node.cmd 并传入 server。请设置 `tool_timeout_sec = 3600` 并重启 Codex，避免客户端提前中断。客户端需允许执行本地启动脚本、在目标目录启动助手、访问本机回环网络和当前用户状态。

## 运行时与登录

Node.js 和 CodeBuddy 完整版可以分别放在任意目录。开发时可选用 runtime/node.exe 和 runtime/codebuddy/bin/codebuddy。第一次发送会在项目目录启动 --serve，向官方服务读取 authenticated 布尔值。已有登录不进行额外登录操作。CodeBuddy 未登录时返回 [官方快速入门](https://www.codebuddy.cn/docs/cli/quickstart)，用户打开 AgentBaton.pyw（或运行 login.cmd）点击登录，在浏览器授权后重试。不会读取其他应用的凭证文件。Web UI 的临时服务密码与腾讯账号登录是两回事。

- 仅在本机回环地址提供官方服务，每个适配器和项目目录组合一个独立随机端口。CodeBuddy 自动打开使用官方带临时密码的 URL。密码不写入 MCP 回复或 Baton 状态文件，但可能出现在本机进程参数或浏览器历史中。不要分享地址。设置 openWeb 为 false 可禁用自动打开，baton_open 仍可手动触发。返回的 web_url 不包含密码。
- `web_auth` 为 `temporary` 时，请使用自动打开的页面或 `baton_open`。为 `fixed` 时，请输入该服务启动时的固定密码。控制台里的 run_id 只用于定位任务。配置文件保存后，旧 MCP 会拒绝新的发送、模型查询和打开网页请求。可继续等待或取消已有任务。重新启动 MCP 后再委派，使用新服务地址。仅修改外部密码文件内容或环境变量时，需先停止旧宿主并重启 MCP。
- 命令行备用审批请本人运行 `.\approve.cmd <run_id>`，键入 YES 只批准本次，其他输入拒绝。多项请求逐项处理。MCP 不暴露批准工具。本机弹窗审批无需登录网页。待审批期间会在安装目录下的 .agent-baton 目录保存宿主定位信息，同一配置路径改密码后仍可找到原任务。找不到审批时不会启动空宿主。
- 项目目录直接交给所选 CLI，具备直接修改真实文件的能力。不会复制选定文件、创建 worktree、自动提交或回滚。只委派可信目录，避免并行改写相同文件。子进程沿用当前用户环境与所选 CLI 正常的本地记录机制。
- MCP 退出不会主动取消任务。stop.cmd 主动关闭本配置的空闲宿主和服务。宿主重启后尝试接管桌面任务的等待，失去原连接的 ACP 任务标记为 interrupted。

## 空闲退出时间

`baton.idleMinutes` 默认 90 分钟。宿主每 30 秒检查一次，若距最近一次宿主调用结束已超过设定时间，并且没有进行中的调用、委派或待审批任务，就关闭后台宿主和它启动的 CodeBuddy 服务。下一次 MCP 工具调用会自动启动宿主。

例如，发送后没有再调用工具，任务运行了两小时，期间不会被空闲计时中止。任务结束后，宿主可能在下一次检查时退出。若一直通过 `baton_wait` 等待，计时从等待返回时重新开始。单独在网页中续聊不会重置计时，长时间只用网页时可调大此值。

## 会话档位

`baton_send` 和命令行 run、send 均可按任务指定，CodeBuddy 可设置默认思考和上下文，DSH 仅支持思考等级。CodeBuddy 选择模型后重新查询可在临时、不持久化的 ACP 会话中核对档位。图形工具不会发送推理消息。

| MCP | 命令行 | 每个助手的配置字段 | 取值 |
| --- | --- | --- | --- |
| effort | --effort | defaultEffort | default、enabled、disabled、minimal、low、medium、high、xhigh、max、highest、lowest |
| context_window | --context-window | defaultContextWindow | default、highest、lowest、200K、1M 或具体正整数 Token 数。K 和 M 分别表示 1000 和 1000000 |

新建任务优先使用显式参数，其次使用该助手的默认值。两者均未设置时沿用 CLI 原生配置。续聊同模型时，Baton 会根据历史委派记录重新验证并应用上次请求的档位，切换模型后不沿用旧要求。显式 default 表示本次不覆盖 CLI 当前值，不能保证清除已有的会话设置。

例如 `{"cwd":"D:/projects/demo","model":"deepseek","effort":"highest","context_window":"highest","message":"只读检查项目入口"}`。模型先于档位解析。歧义候选可附带模型声明的能力。确认型号后保留两个档位参数，使用精确模型 ID 再发送。

- 思考档位按 minimal、low、medium、high、xhigh、max 排序，取当前会话可选值与模型声明等级的交集。enabled 和 disabled 不参与高低排序。明确指定 max 时不改用 xhigh。
- 上下文按可选窗口的数值选取。若 CLI 不提供选择器，只有当前预算已确认与指定值一致才接受。此时 highest 还要求当前预算等于标称上限，无法推断最低档。切换模型时清除旧用量信息。
- 调用 `baton_models` 传 `details: true`（命令行 `models --details`），模型列表附带厂商声明的 efforts、max_input_tokens，capabilities 仅描述当前会话。context_windows 为空表示当前未提供窗口选择器。实际窗口来自 context_window 配置项或 usage_update.size，未知返回 null。
- 不支持或无法验证时，返回 effort_unsupported、context_window_unsupported、context_window_unverified 或 option_unverified。协议拒绝写入或回读不匹配时也可能返回工具错误。没有 run_id 就不要调用 wait。设置按顺序应用，若后续失败，已写入的会话设置可能保留，但不提交任务正文。
- 运行回执中的 effort、context_window 为提交前核对的值。原生服务可能在推理过程中动态调整。历史记录中的 preferences 保存请求的档位策略。

## 工具契约

只需编辑 package.json 的 baton 部分。baton.idleMinutes 控制空闲时间，baton.codebuddy 包含以下设置。修改前停止旧宿主，重启 MCP 后生效。

- 密码优先级为 password、passwordEnv、passwordFile，均为空时随机生成。密码支持 16–256 位字母、数字或 ._~+/=-，建议使用密码管理器生成的 32 位随机串。文件相对路径从配置文件所在目录解析。固定密码不会放进打开链接，需在网页中输入，可由浏览器管理。不同项目端口仍会变化。请勿把密码发给 AI 或提交至仓库。
- showConsole 为 true 时在 Windows 为每个 CodeBuddy 服务打开独立状态控制台，显示目录、地址、运行标识、模型和状态。关闭窗口只隐藏状态，停止服务使用 stop.cmd。不会打印密码、原始日志或对话。
- defaultModel 为新会话默认模型 ID。留空沿用原生配置。续聊保持原会话模型。baton_send 的 model 参数优先，切换后可能保留在该会话。模型不可用时拒绝发送。

| MCP 工具 | 参数 | 结果 |
|---|---|---|
| baton_models | cwd、可选 harness、session_id 和 details | 查询当前模型和可用 ID。省略会话时创建空会话，不发消息 |
| baton_send | cwd 绝对目录、message、可选 harness、session_id、model、effort、context_window、background、timeout_ms | 默认等待本轮结束、需命令行审批或超时。并行派发使用 background 为 true，只返回回执。相同会话正在执行时拒绝第二次发送 |
| baton_wait | run_ids 数组、可选 timeout_ms | 等待任一运行结束、需要人工介入或超时。timeout_ms 可缩短本次等待，不能延长配置的等待时限 |
| baton_history | 可选 cwd 和 harness | 最近 20 次委派及此前仍活动的任务，不含正文 |
| baton_result | run_id、可选 offset 和 limit | 分页读取该轮已保存的助手回复。默认 8000 字符，每次最多 16000 |
| baton_open | run_id | 仅 CodeBuddy 可打开对应项目官方 Web UI |
| baton_cancel | run_id | 请求宿主停止。需等待最终取消回执 |

wait_timeout 仅表示此次等待到期，开启自动续等时用原 run_ids 再等。多任务返回后移除已结束 ID。needs_input 时提示用户处理再等。客户端取消等待只断开订阅。不要重复调用 history 轮询。send 回复丢失时先检查历史，避免重复派发。CLI 的 send 仍只返回回执，run 会等待一次。

### 委派结果与验收

`turn_ended` 说明本轮结束，Codex 还需独立审核文件、差异与测试。未覆盖的结束原因返回 `incomplete`。故障恢复不会重新派发任务或执行工具。

- `requested_model` 是用户输入的模型条件，`model` 是选定的模型 ID，`actual_model` 取自桌面最后一条助手消息的来源。ACP 无此证据时返回 null。耗时 `duration_ms` 从任务受理算到记录结束，包含等待审批及重连。
- `changed_files` 仅汇总本轮工具报告的差异路径，保留兼容字段 `reported_diffs`。没有报告时为 null，不能据此认定工作区没有变化。最多收录 60 条路径和 30 条测试命令，超限标记 `evidence_truncated`。
- `tests` 记录能识别的简单测试命令类别和执行状态。未识别时为 null。observed 表示发现调用，tool_completed 表示工具已结束，exit_zero 表示报告退出码 0，failed 表示工具或命令失败。不会凭助手自述判断测试通过。检查 `review` 的复核提示、`failed_tools` 和 `user_intervened`，再决定是否接受结果。
- `summary` 保留回复末 4000 个 Unicode 码点。桌面取本轮最后一条助手消息的文本，ACP 拼接本轮助手文本块。若 `summary_truncated` 和 `reply_available` 都为真，可在任务管理中点击“查看长回复”，或调用 `baton_result`，命令行使用 `.\baton.cmd result --run-id <编号> --offset 0`。按返回的 next_offset 继续读取，直到为 null。coverage 为 full 表示所取文本完整，tail 表示仅保留末 256000 个码点，summary_only 表示旧记录或仅有摘要。
- 长回复以明文保存在当前服务数据目录的 `reply-<任务编号>.txt`，随对应后台历史一起清理。回复可能包含敏感信息。不要分享数据目录。工具证据不保存原始命令、工具输出和推理块。旧版本缺少的证据不会推测补全。

## 分发

运行 pack.ps1 生成 dist/agent-baton-source.zip。打包时只从模板生成默认禁用的 package.json，排除 runtime、项目记录、测试环境与密钥。新用户自行准备 Node 22.15+，可使用 DeepSeek Harness 或 [官方 CodeBuddy Code](https://www.codebuddy.cn/docs/cli/quickstart) 完整包。完整版 CodeBuddy 可在 MCP 目录运行以下命令保存两个外部路径并输出 Codex 接入配置。

```powershell
.\configure.ps1 -NodePath 'D:\Program Files\Node.js\node.exe' -CodeBuddyEntry 'D:\apps\codebuddy\bin\codebuddy'
```

指定的 CodeBuddy 入口必须是受信任的完整 JS 启动文件，不能传 npm 的 .cmd。路径保存在 package.json 的 `baton.nodePath` 和 `baton.codebuddy.entry`。可用 BATON_CONFIG 指定运行时配置文件绝对路径，CodeBuddy entry 相对于该文件解析。未启用时不下载、不启动 CLI。

宿主通过带双向 HMAC 握手的命名管道连接。[数据目录](#数据目录与清理)下保存 IPC 密钥和本地 runs.json，包含目录、会话 ID 及回复摘要，按敏感文件保管。分发时仅发送源码包，不复制本机状态。

参考 [CodeBuddy ACP 文档](https://www.codebuddy.cn/docs/cli/acp) 和 [Web UI 文档](https://www.codebuddy.cn/docs/cli/web-ui)。当前验证版本为 CodeBuddy 2.188.1，升级后请复测。
