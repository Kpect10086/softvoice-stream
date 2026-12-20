@echo off
setlocal
call "%~dp0Run.cmd" --demo
set "SV_RESULT=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %SV_RESULT%
