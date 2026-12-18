@echo off
setlocal
echo Agent Baton - Checking approval request...
call "%~dp0src\node.cmd" || exit /b 1
"%BATON_NODE%" "%~dp0src\local.mjs" approve "%~1"
