@echo off
setlocal
if not defined BATON_NODE set "BATON_NODE=%~dp0runtime\node.exe"
codex -c "mcp_servers.agent_baton={command='%BATON_NODE%',args=['%~dp0src\server.mjs'],tool_timeout_sec=3600}" %*
