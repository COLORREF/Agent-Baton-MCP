@echo off
setlocal
if not defined BATON_NODE set "BATON_NODE=%~dp0runtime\node.exe"
"%BATON_NODE%" "%~dp0src\local.mjs" approve "%~1"
