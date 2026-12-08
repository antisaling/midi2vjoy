@echo off
setlocal
title Melodics Drum Kit (8BitDo kick)
set "REPO=%~dp0."
set "PYGAME_HIDE_SUPPORT_PROMPT=1"
pushd "%REPO%" || exit /b 1
".venv\Scripts\python.exe" -u -m midi2vjoy.melodics
set "STATUS=%errorlevel%"
popd
if not "%STATUS%"=="0" pause
exit /b %STATUS%
