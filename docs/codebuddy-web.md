# CodeBuddy Code 2.188.1 双向会话实测

2026-12-17，Windows，独立目录 .lab/baton-cli。使用官方 --serve、127.0.0.1、临时随机密码、默认权限、独立 Edge 浏览器上下文和另一条 HTTP ACP 连接。服务退出时关闭浏览器并回收进程。未向会话存储写入伪造记录。

测试脚本保存在本机 .lab/webtest.cjs。通过 POST /api/v1/acp/connect 获取连接，再向 /api/v1/acp 发送 initialize、session/new、session/prompt。此调用层可由 MCP 封装，本轮没有通过 Codex 注册调用。

第一条测试会话在服务重启后仍能打开。第二条会话的测试顺序如下。

1. API 发送 BatonWeb84，要求记住 MINT，只回答 PONG84。返回 end_turn。原页面停在旧会话，等待 3 秒未自动切换。刷新后看到本轮问答。
2. 从网页原生输入框追问颜色并要求记住 OSLO，没有重述颜色。页面出现独立回答 MINT。
3. 使用原 API 连接与同一 sessionId 追问城市并附加 -SYNC84，没有重述城市。收到 OSLO-SYNC84，end_turn。完成后约 2.5 秒检查已打开的会话，未刷新即看到答案，刷新后仍在。

结论为跨客户端多轮上下文与历史可见。没有验证逐字流、并发输入、工具审批同步，或每次都能自动定位新会话。下一步在 MCP 中保留 sessionId 并验证显式定位路径。官方 Web UI 与 WorkBuddy 桌面是两个不同界面。
