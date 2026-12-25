> 历史调研存档，文中的候选方案不代表当前适配器支持范围。现行说明见 [使用指南](usage.md)。

# Agent Baton MCP 第一阶段验证

2026-12-17 · Windows · 本机独立测试项目 · Node.js 24.24.0

**建议先交付 WorkBuddy 可见会话的受控试验版，同时以独立版 CodeBuddy ACP 验证可靠的任务协议。** TRAE 两个窗口都值得保留，下一步优先验证项目 Hook。三者都没有通过“程序稳定指定目录并自动创建原生可见会话、可靠发送、审批及恢复”的全链路验收。当前交付是只读等待 MCP 和实验脚本，没有注册到 Codex。

## 实机证据

“实测”表示本机已发生且有界面、文件或协议回包可核对。“候选”有官方资料或本机入口依据。“未通过”只针对本次版本与路径。测试通过 Windows 桌面交互发消息时，没有通过代码直接调用内部会话控制器。

| 验证项 | WorkBuddy 5.13.1 | CodeBuddy Code 2.188.1 独立版 | TRAE CN 3.4.37 IDE 窗口 | TRAE CN 普通 Agent 窗口 |
|---|---|---|---|---|
| 指定目录与创建会话 | 实测，桌面选择本地文件夹后发送 | 实测，ACP 新建，进程 cwd 与参数相同 | 实测，命令行开目录，编辑器旁发送 | 实测，切到 Agent 后确认本地目录再发送 |
| 原生可见性 | 实测，分组、独立标题、处理中、待确认、回复和停止 | 有结构化事件，未见绑定 WorkBuddy 窗口的证据 | 实测，任务、耗时、回复、文件变更 | 实测，实时搜索、读取、停止按钮、结果及文件变更 |
| 项目读写 | 两读一写，文件吻合 | Read 成功，Shell 读取成功，未做写入测试 | 两个输入，写入吻合 | 两个输入，写入吻合 |
| Shell、构建、调试、联网搜索 | 未测 | 只读 Bash 实测，其余未测 | 未测 | 未测 |
| 完成、异常和人工介入 | 结束与取消有本地事件，审批见 UI，未验证可靠审批和失败回调 | 结束、工具状态、审批、取消实测，未穷尽异常 | 完成见 UI，Hook 候选 | 完成见 UI，Hook 在该窗口的适用性待测 |
| 连续性 | 多轮记忆、按 ID 跳回、重启等待器回放实测 | 同进程两轮与新进程加载实测 | 第二轮记忆实测 | 可见 IDE 任务，同一任务跨窗口继续未测 |
| 账号与配置 | 沿用桌面现状 | 本机未重新登录即可运行，未核验账号归属 | 沿用当前状态 | 沿用当前状态 |
| 长任务与并行 | 单会话真实事件等待，双会话为模拟测试 | 可持有 ACP 进程，未做压力测试 | 未测 | 未测 |

用户界面仅观察产品公开显示的信息。各产品的计划展示、工具展开细节、运行中追加指令、长时间断网、休眠唤醒、小时级执行、Git worktree 和多个真实任务同时运行均待专项验收。未测试桌面 Shell，桌面交互技能限制通过 UI 间接执行终端命令。未代点安全审批。未修改原程序文件、权限、登录、全局 Hook 或 Codex 配置。

### 独立测试设计

每个目录从 106 个输入文件开始，104 个 21,000 字节的填充文件、随机 seed.txt 和 data/105.txt，总量约 2.18 MB。三个桌面项目各由目标应用直接创建一个 proof.txt。独立核验所有填充文件、输入标记、输出值和文件数量。这个测试证明可直接以大于旧上限的目录工作，没有测量全量索引、上下文容量或一次读入所有文件。

| .lab 下的目录 | 实测结果 |
|---|---|
| baton-wb | `c3e465c02a\|tail-wb`，界面首轮 25 秒，下一轮 4 秒，第三轮 3 秒 |
| baton-cli | 读到随机值，Shell 输出 `tail-cli`，保持 106 个文件 |
| baton-trae | `daa37e2c5b\|tail-trae`，界面 7 秒，追问正确答出青蓝 |
| baton-solo | `a0b3b55e7b\|tail-solo`，界面 16 秒，显示一个文件变更 |

### 1. WorkBuddy

实际窗口来自 versions/5.13.1/WorkBuddy-app.exe，外层启动器文件版本为 5.12.3.0。原生路径为“新建任务 → 选择分组 → 选择本地文件夹”。测试词被界面识别为敏感信息，出现“待确认”。之后当前目录文件写入成功。后续追问正确返回第一轮的虚构测试词。没有复制真实凭证。[官方版本说明](https://www.workbuddy.cn/docs/workbuddy/Changelog-5.11.2)也记录了新建会话时的本地目录入口。

实测从新任务空白页通过启动器传入 `workbuddy://chat/<sessionId>`，成功找回含 WAIT-OK 的原生历史。该路由属于版本相关行为。没有验证通过此路由指定新目录或自动发消息。系统注册 URI、安装包中存在 IPC 组件都不足以证明可用的第三方消息协议。没有连接未公开的特权服务。[WorkBuddy Open API](https://open.workbuddy.cn/docs/openapi)区分 PC 本地助理消息接口和云任务 ACP/SSE，涉及应用注册及 OAuth。没有把云任务视为本机目录会话，没有代为注册或提取凭据。

在仅对应 baton-wb 的项目子目录中发现以会话 UUID 命名的 JSONL。最终记录的 sessionId 可为空，文件名提供关联，cwd 必须匹配。第一轮记录的 turnFileChanges 包含 add proof.txt，核对磁盘后确认。记录是本机私有格式，升级后应重新探测。

| 轮次 | 读取起点（字节） | requestId | stopReason |
|---|---:|---|---|
| 1 | 0 | 已脱敏 | end_turn |
| 2 | 39597 | 已脱敏 | end_turn |
| 3 | 47743 | 已脱敏 | end_turn |
| 4 | 53829 | 已脱敏 | end_turn |
| 5 | 62708 | 已脱敏 | cancelled |

第三轮先订阅文件变化，再从 UI 发出请求。等待器只产出一次终态，进程退出后从 47743 重放得到同一 ID、同一游标 53084。第四轮停止操作与自然完成相邻，界面显示已完成，不能因为按下停止就宣布取消。第五轮界面明确显示“用户已取消 12s”，记录与之相符。当前按游标识别下一条终态，人工插话、并发追加和请求重试可能错配，生产适配器需要请求确认与 requestId 绑定。

### 2. 腾讯 CLI 的两个发行物

- 标准命令搜索未命中独立 codebuddy。WorkBuddy 自带 app.asar.unpacked/cli，包名 @genie/agent-cli，版本 2.185.0。普通入口能给出版本，直接 --help 报缺少 ../dist/codebuddy。按所附启动器的 lite-wb 分支可运行帮助和流式非交互请求。未替换或补齐应用内文件。
- 内置版以默认权限请求 Bash，工具记录为 incomplete，原因是非交互模式无法弹出审批。外层仍为 result success、退出码 0，permission_denials 为空。随后 --resume 复用原 ID，但返回 error_during_execution，记录提示需要登录，退出码仍为 0。该测试未证明内置入口可独立复用桌面登录。CLI 记录在 .codebuddy，桌面测试在 .workbuddy。未将前者写入后者。
- 独立版从官方 npm 下载，SHA-512 与本地 ZIP 的 package-lock 匹配，仅在 .lab 解包。通过 [CodeBuddy ACP](https://www.codebuddy.cn/docs/cli/acp) stdio 协议握手，声明支持 load，实际 session/new、session/prompt、session/load 都成功。第一次 Read 的工具状态从 pending 到 completed，随后同一会话记得 TEAL。首次 Shell 审批返回取消，协议收到 cancelled。新进程恢复后也记得该颜色。权限请求里可能没有 kind，不能仅凭工具类型决定授权。另一次在用户明确授权后仅对原会话精确命令 `cat data/105.txt` 返回一次 allow_once，Bash completed、结果包含 tail-cli、最终 end_turn。临时授权脚本已移除，保留的探针遇到审批都取消。
- 探针收到结果后关闭输入，等待 3 秒仍未退出则回收自己启动的子进程，实测 exit 为 null。该行为仅用于诊断。生产应由常驻服务持有进程，验证优雅关闭、异常中断和恢复。ACP 交互可以独立验证，但目前没有可靠证据表明外部 ACP 会话可在 WorkBuddy 原生窗口同步展示。[非交互模式说明](https://www.codebuddy.cn/docs/cli/headless)和[独立 Web UI](https://www.codebuddy.cn/docs/cli/web-ui)可用于后续对照。

### 3. TRAE CN 的两个窗口

启动器为 `C:\Program Files\Trae CN\bin\trae-cn.cmd`，可执行文件产品版本 3.4.37，chat 帮助页另显示 1.107.1。顶层 --mode ide 与 --mode agent 指窗口，chat 子命令的 --mode 含义不同。

- IDE 测试使用 --mode ide --new-window 加目录。chat -r 发送无工具 BATON-CHAT-73 探针退出码为 0，但目标任务列表仍为 0，未看到提示或回答。随后通过原生编辑区发送并成功写入。该测试项目状态中可见 lastActiveSessionId，未将自动建议缓存当作完成事件。
- 普通模式使用 --mode agent --new-window 加 baton-solo，实际也出现了带编辑器的项目窗口。点击右上角 Agent 后，另一个窗口显示本地 baton-solo 已选中，还能看到先前的 baton-trae 任务。提交后观察到实时搜索、读取、生成与落盘。没有修改现有审批模式。参见[官方 Agent 窗口说明](https://docs.trae.cn/ide_get-started-with-the-agent-window?lang=zh)。
- [官方 Hook 事件](https://docs.trae.cn/ide_hook-configuration-reference)提供 Notification 的 idle_prompt、permission_prompt、document_review、ask_user_question，适合验证完成和人工介入。Stop 可被阻断，不能直接视作成功。启用涉及[原生安全确认](https://docs.trae.cn/ide_automate-actions-with-hooks)，此次未配置。未读取不可直接解析的会话数据库内容，未尝试解密。后续在另一个专用项目由用户审阅启用项目 Hook，验证两个窗口是否都提供稳定 session_id、工具失败和取消事件。

## 参考实现与设计取舍

研究了 [dsh-baton](https://github.com/JialaoLiu/dsh-baton) 的 main 源码，读取时根包和 host 均为 0.7.1，MIT。以下为设计借鉴，PoC 代码独立编写。

| 源码 | 关键行为与复用点 |
|---|---|
| [host/lib/index.js](https://github.com/JialaoLiu/dsh-baton/blob/main/host/lib/index.js) | 注入 sessionController 和 workspaceRegistry，通过工作区、create、prompt 和请求标识走宿主会话。可见性来自宿主集成。应把这种能力单列为 native_send。 |
| [host/lib/client.js](https://github.com/JialaoLiu/dsh-baton/blob/main/host/lib/client.js) | 浏览器侧借用消息来源标识显示委派来源。不同产品没有对应渲染扩展时，可在任务正文显示简短来源。 |
| [src/server.mjs](https://github.com/JialaoLiu/dsh-baton/blob/main/src/server.mjs) 与 [src/mcp.mjs](https://github.com/JialaoLiu/dsh-baton/blob/main/src/mcp.mjs) | 前者持有 stdio 并转发给子进程，更新时旧调用能完成。后者按客户端窗口切分 wait，多任务并发等待、保留晚到结果。 |
| [src/core.mjs](https://github.com/JialaoLiu/dsh-baton/blob/main/src/core.mjs) 与 [Windows 指南](https://github.com/JialaoLiu/dsh-baton/blob/main/WINDOWS.md) | 区分 host 和 headless。Windows 本地控制使用命名管道。host 路径有长等待，部分 headless 路径仍有内部轮询，不能笼统视为完全无轮询。 |
| 桌面 ZIP 的 mcp/agent-server.mjs | 文件清单最多 100 个，合计 2 MiB，快照、隔离副本、候选变更回收。WorkBuddy 路径实际锁定独立 CLI 2.188.1，单独配置目录，工具白名单无 Shell。保留验收、证据和敏感路径意识。 |
| ZIP 的 mcp/workbuddy-run.mjs | 解析流式事件，180 秒无进展、480 秒总时限或调用取消均可能杀掉子进程。保留结构化工具事件解析，将运行所有权移出单次调用。 |

## 推荐落地顺序

1. **WorkBuddy 原生优先**。新任务由桌面桥核对进程、窗口、空白输入、分组、规范路径和发送回执，失焦或歧义即暂停。已有会话先用深链接定位，再校验项目和会话。UI 自动化只能作为明确标注的实验路径，不能抢占正在使用的窗口、代点审批、盲目重发。已验证的是人工可观察的外部桌面操作，尚无可发布的自动发送驱动。正式版本优先争取厂商提供会话接口或宿主扩展。
2. **独立 CodeBuddy ACP**。作为可重连的协议实现和显式可选后台模式，使用独立进程和 cwd，保持默认审批，拒绝将不可交互的请求当成功。不允许从用户选择的桌面目标静默切换到 CLI。优先补齐审批转交与断线恢复，独立 Web UI 能否附着同一轮也需实测。
3. **TRAE IDE，再覆盖普通 Agent 窗口**。复用项目打开能力，寻找可靠的“新会话 + 发消息 + 返回会话 ID”入口。分别验证项目级 Notification 及 Stop 的先后关系与窗口适用性。IDE 侧重点是代码与测试，普通窗口侧重点是跨任务展示。
4. **后续适配**。DeepSeek Harness 优先评估复用上游 host 与协议，保留 MIT 声明并固定兼容版本。OpenCode、Claude Code、Antigravity 独立声明各项能力，不因具有 CLI 就声称支持桌面可见会话。

### 目标协议与边界

- Codex → stdio MCP → 当前 Windows 用户专属命名管道 → 常驻服务 → 各适配器。服务保存 SQLite 运行表和只含必要元数据的事件表。系统限制管道 ACL，应用层校验会话归属。无需共享登录密钥。PoC 尚未创建服务或常驻进程。
- send 接受 harness、cwd、workspace_mode、可选 session_id、task、验收条件和幂等键。先落 run_id，再记录 native_session_id、native_request_id、基线和回执。客户端重试按键去重，发出但回执丢失时进入待核实，禁止自动重发。对同一会话串行派发，运行中追加要求仅在宿主明确支持时开放。
- wait 接受 run_ids、after_seq、timeout_ms。先订阅再补读，任一完成、失败、取消或需要干预时返回；同时到达的事件入库，下一次按游标续取。客户端预算减安全余量作为单次窗口，超时只返回 wait_timeout。通知取消只解绑等待；显式 cancel 才发送中止请求，收到宿主确认才记为 cancelled。无需主模型调用 status、读日志或接收 token 流。
- 用户从原生界面继续审批。只有经过明确授权的独立协议模式才把权限请求转交给用户，永不默认批准。宿主无法确认时标记 unknown 或 disconnected。重启优先读取持久事件、重连宿主或加载原会话，恢复历史不等于恢复中断的计算。
- 结果区分 turn_ended 和 verified。文件证据比较任务前后的 Git 状态、未跟踪文件及相关内容摘要，区分既有改动；工具证据记录命令、退出状态和测试结果；需求逐条标记通过、失败、未测。默认只回传短摘要与必要路径，原始对话、推理内容和凭证不进主模型。Codex 最终验收。
- 直接目录保留本地工作状态，同目录并行写入需互斥。worktree 只用于满足条件的 Git 仓库，明确起点分支和未提交内容处理，禁止自动覆盖、清理或合并。本工作区未初始化 Git，本轮未创建 worktree。

下一阶段验收至少包括两项并行真实任务、一次中途干预、一次用户取消、强制断开 MCP 后重连、真实失败、覆盖客户端等待超时及超过 8 分钟的任务，再进行小时级测试。现有证据不足以承诺长时间无人值守运行。
