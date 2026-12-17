@echo off
if defined BATON_NODE goto check
for %%D in ("%~dp0..") do set "BATON_ROOT=%%~fD"
for /f "usebackq delims=" %%N in (`powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $file=Join-Path $env:BATON_ROOT 'package.json'; if (Test-Path -LiteralPath $file) { $p=([IO.File]::ReadAllText($file) | ConvertFrom-Json).baton.nodePath }; if (!$p) { $p=Join-Path $env:BATON_ROOT 'runtime\node.exe'; if (!(Test-Path -LiteralPath $p)) { $p=(Get-Command node.exe -CommandType Application | Select-Object -First 1).Source } }; $p"`) do set "BATON_NODE=%%N"
:check
if defined BATON_NODE if exist "%BATON_NODE%" exit /b 0
echo Cannot find node.exe. Check AgentBaton.pyw or BATON_NODE. 1>&2
exit /b 1
