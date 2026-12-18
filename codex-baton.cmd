@echo off
setlocal
call "%~dp0src\node.cmd" || exit /b 1
codex -c "mcp_servers.agent_baton={command='%BATON_NODE%',args=['%~dp0src\server.mjs','--long-wait'],tool_timeout_sec=3600}" %*
