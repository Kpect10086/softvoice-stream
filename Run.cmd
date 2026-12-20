@echo off
setlocal EnableExtensions DisableDelayedExpansion
if not defined SOFTVOICE_RUNTIME set "SOFTVOICE_RUNTIME=%~dp0runtime"
if not exist "%SOFTVOICE_RUNTIME%\python\python.exe" (
  echo No runtime. Use Setup.cmd first or set SOFTVOICE_RUNTIME.
  if "%~1"=="" pause
  exit /b 2
)
"%SOFTVOICE_RUNTIME%\python\python.exe" -I -B -X utf8 -u "%~dp0run.py" %*
set "SV_RESULT=%ERRORLEVEL%"
if not "%SV_RESULT%"=="0" if "%~1"=="" pause
exit /b %SV_RESULT%
