@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "SV_FILE=coopanion-local-voice-0.5.8-windows-x64.zip"
set "SV_URL=https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.8/%SV_FILE%"
set "SV_HASH=1fdc5b3d57c4ddf0cfffcd57b02baf4b54cbd9a02f525bf971758f23f40ce4d8"
set "SV_ARG=%~1"
set "SV_INTERACTIVE="
if not defined SV_ARG set "SV_INTERACTIVE=1"
if exist "runtime" (
  echo Existing runtime left untouched. Try Run.cmd --devices
  goto fail
)
if /i "%~1"=="--download" goto download
if defined SV_ARG (
  set "SV_ARCHIVE=%~f1"
  goto verify
)
for %%A in ("%CD%\%SV_FILE%" "%CD%\..\%SV_FILE%" "%USERPROFILE%\Downloads\%SV_FILE%") do if exist "%%~fA" set "SV_ARCHIVE=%%~fA"
if defined SV_ARCHIVE goto verify
echo Original runtime from Asryto, Windows x64, 1.09 GiB
echo %SV_URL%
choice /C YN /M "Download into this folder now"
if errorlevel 2 goto fail
if not errorlevel 1 goto fail
:download
set "SV_ARCHIVE=%CD%\%SV_FILE%"
if exist "%SV_ARCHIVE%" goto verify
if exist "%SV_ARCHIVE%.part" (
  echo An incomplete .part file exists. Move it aside before retrying.
  goto fail
)
curl.exe -fL --proto "=https" --proto-redir "=https" --retry 2 -o "%SV_ARCHIVE%.part" "%SV_URL%" || goto fail
set "SV_ARCHIVE=%CD%\%SV_FILE%.part"
:verify
echo Verifying the official archive...
powershell.exe -NoLogo -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::OpenRead($env:SV_ARCHIVE))).Replace('-','') -ne $env:SV_HASH) { throw 'Unexpected SHA-256. Refusing to unpack.' }" || goto fail
if "%SV_ARCHIVE%"=="%CD%\%SV_FILE%.part" (
  ren "%SV_ARCHIVE%" "%SV_FILE%" || goto fail
  set "SV_ARCHIVE=%CD%\%SV_FILE%"
)
set "SV_STAGE=.runtime-%RANDOM%-%RANDOM%"
mkdir "%SV_STAGE%" || goto fail
echo Extracting to a new folder...
tar.exe -xf "%SV_ARCHIVE%" -C "%SV_STAGE%" || goto fail
if not exist "%SV_STAGE%\python\python.exe" goto fail
if not exist "%SV_STAGE%\portable-manifest.json" goto fail
if exist "runtime" goto fail
ren "%SV_STAGE%" runtime || goto fail
echo Ready. Double-click Start.cmd to preview a voice or set up the extension.
if defined SV_INTERACTIVE pause
popd
exit /b 0
:fail
echo Setup incomplete. Read README.md for offline installation.
if defined SV_INTERACTIVE pause
popd
exit /b 1
