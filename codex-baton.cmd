@echo off
setlocal
codex -c "mcp_servers.agent_baton={command='%SystemRoot%\System32\cmd.exe',args=['/d','/v:off','/c','call','%~dp0src\node.cmd','server'],tool_timeout_sec=3600}" %*
