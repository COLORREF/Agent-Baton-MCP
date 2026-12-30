@echo off
if /i "%~1"=="server" setlocal DisableDelayedExpansion
set "BATON_RESOLVED="
for /f "usebackq delims=" %%N in (`""%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -File "%~dp0resolve-node.ps1""`) do set "BATON_RESOLVED=%%N"
if not defined BATON_RESOLVED goto failed
if not exist "%BATON_RESOLVED%" goto failed
set "BATON_NODE=%BATON_RESOLVED%"
if /i not "%~1"=="server" exit /b 0
"%BATON_NODE%" "%~dp0server.mjs"
exit /b %errorlevel%
:failed
echo Cannot find node.exe. Check AgentBaton.pyw or BATON_NODE. 1>&2
exit /b 1
