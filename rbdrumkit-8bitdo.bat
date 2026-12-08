@echo off
setlocal
title Rock Band Drum Kit (8BitDo kick)
set "REPO=%~dp0."
set "PY=%REPO%\.venv\Scripts\python.exe"
set "PYGAME_HIDE_SUPPORT_PROMPT=1"

pushd "%REPO%" || exit /b 1
if /i "%~1"=="--probe" (
    "%PY%" -u -m midi2vjoy.kick_input
    goto finish
)

rem Find the Roland input by name because Windows MIDI IDs can change.
"%PY%" -c "import sys, pygame.midi as m; m.init(); sys.exit(next((i for i in range(m.get_count()) if m.get_device_info(i)[1] == b'TD-1' and m.get_device_info(i)[2]), 255))"
set "MIDI_ID=%errorlevel%"
if "%MIDI_ID%"=="255" (
    echo TD-1 not found. Is it plugged in and switched on?
    goto finish
)

echo TD-1 found on MIDI input %MIDI_ID%. Press Ctrl+C to stop.
"%PY%" -u -m midi2vjoy.midi2vjoy -m %MIDI_ID% -c td1_rockband.conf --accessory-kick %*

:finish
popd
pause
