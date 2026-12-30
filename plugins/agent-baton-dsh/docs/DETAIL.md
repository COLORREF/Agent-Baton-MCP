# Delegate a task from Codex

This plugin connects Agent Baton MCP to DeepSeek Harness Desktop on the same Windows computer. Open the project's session list to follow a task, review tool requests, answer questions or continue an existing conversation.

## Get started

1. Keep this plugin and its component enabled. In **AgentBaton.pyw → DeepSeek Harness**, select the desktop option for native sessions and approvals.
2. Click **获取模型** to check the connection. Leave the default model blank to use the desktop selection. The desktop app already has your providers and API keys.
3. Save the settings and restart Codex. Try this request in a project you trust.

> Ask DeepSeek Harness to inspect this project's directory structure without making changes. List three main entry points, wait for the task to finish and verify the result.

## During a task

- **Progress** — Select the session in the corresponding project. Separate sessions can run concurrently.
- **Approvals and questions** — Respond in the desktop app under your existing permission policy. The plugin never grants approval on your behalf. By default, Codex waits quietly for a reply summary and tool counts.
- **Follow-up and cancellation** — Ask Codex to continue with the original project and session ID, or specify which task to cancel. Cancellation leaves completed edits in place.

## Connection and access

The plugin receives tasks through a local named pipe. Protect the bridge key in your user directory. If the connection drops, check the original session before retrying to avoid duplicate work.

Open **AgentBaton.pyw → DeepSeek Harness → 检查安装与连接** to check the installation source, registration and live connection. Finish active tasks and exit Desktop before changing the plugin. Restart Desktop to load a linked update. Use the manual copy update for file installations. ACP mode works independently.

[Agent Baton MCP project](https://github.com/COLORREF/Agent-Baton-MCP)
