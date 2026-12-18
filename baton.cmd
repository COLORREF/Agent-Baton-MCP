@echo off
setlocal DisableDelayedExpansion
call "%~dp0src\node.cmd" || exit /b 1
"%BATON_NODE%" "%~dp0src\cli.mjs" %*
exit /b %errorlevel%
