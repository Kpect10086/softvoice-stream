@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
if /i "%~1"=="--choose" goto choose
if defined SOFTVOICE_RUNTIME goto verify
if exist "runtime.path" set /p "SOFTVOICE_RUNTIME="<runtime.path
if defined SOFTVOICE_RUNTIME goto verify
if exist "runtime\portable-manifest.json" (
  set "SOFTVOICE_RUNTIME=%CD%\runtime"
  goto verify
)
:menu
echo.
echo   轻语流 0.2.0  /  Windows x64
echo.
echo   [1] 首次安装，下载并校验轻核 0.5.8 运行包，约 1.09 GiB
echo   [2] 已有运行包，选择其中的 portable-manifest.json
echo   [0] 退出
choice /n /c 120 /m "请选择 "
if errorlevel 3 goto done
if errorlevel 2 goto choose
if not errorlevel 1 goto done
call Setup.cmd --download
if errorlevel 1 goto fail
set "SOFTVOICE_RUNTIME=%CD%\runtime"
goto verify
:choose
powershell.exe -NoProfile -STA -Command "$ErrorActionPreference='Stop';Add-Type -AssemblyName System.Windows.Forms;$p=New-Object System.Windows.Forms.OpenFileDialog;$p.Filter='SoftVoice 0.5.8|portable-manifest.json';if($p.ShowDialog() -ne 'OK'){exit 2};$d=Split-Path -Parent $p.FileName;if($d -notmatch '^[a-zA-Z]:\\'){throw 'Select a local drive'};[IO.File]::WriteAllText((Join-Path $PWD 'runtime.path'),$d,(New-Object Text.UTF8Encoding($false)))"
if errorlevel 1 goto menu
set /p "SOFTVOICE_RUNTIME="<runtime.path
:verify
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop';$d=$env:SOFTVOICE_RUNTIME;if($d -notmatch '^[A-Za-z]:\\' -or $d.Contains([char]34)){throw 'Local directory required'};function Get-SoftVoiceDigest($n){$s=[IO.File]::OpenRead([IO.Path]::Combine($d,$n));try{return [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($s)).Replace('-','')}finally{$s.Dispose()}};if((Get-SoftVoiceDigest 'portable-manifest.json') -ne '2a9de73f82aac5447bd191b5d585cf37e98eec3d4226243df0cfebdadf38dbfb' -or (Get-SoftVoiceDigest 'python\python.exe') -ne '4d6f5f81a4bca11191c4c7c6b43632694d0a4ce74e068619d8fdc161d469859a'){throw 'Expected SoftVoice 0.5.8 Windows x64'}"
if errorlevel 1 (
  if /i "%~1"=="--check" exit /b 1
  echo 运行包不匹配，请重新选择。
  goto menu
)
set "SV_MODE="
if /i "%~1"=="--check" set "SV_MODE=--check"
if /i "%~1"=="--preview" set "SV_MODE=--preview"
"%SOFTVOICE_RUNTIME%\python\python.exe" -I -B -X utf8 -u "%CD%\windows_assistant.py" %SV_MODE%
if errorlevel 1 goto fail
:done
popd
exit /b 0
:fail
echo 启动失败，请查看上面的提示和安装说明。
if "%~1"=="" pause
popd
exit /b 1
