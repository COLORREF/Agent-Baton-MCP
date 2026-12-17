@echo off
setlocal
call "%~dp0src\node.cmd" || exit /b 1
"%BATON_NODE%" "%~dp0src\local.mjs" approve "%~1"
