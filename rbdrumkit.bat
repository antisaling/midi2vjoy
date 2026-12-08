@echo off
title Rock Band Drum Kit (midi2vjoy)
set "REPO=%~dp0."
set "PY=%REPO%\.venv\Scripts\python.exe"

rem Find the TD-1's MIDI input ID (it can change when other devices are plugged in).
rem The ID comes back as the exit code; 255 means not found.
set PYGAME_HIDE_SUPPORT_PROMPT=1
"%PY%" -c "import sys, pygame.midi as m; m.init(); sys.exit(next((i for i in range(m.get_count()) if m.get_device_info(i)[1] == b'TD-1' and m.get_device_info(i)[2]), 255))"
set MIDI_ID=%errorlevel%

if "%MIDI_ID%"=="255" (
    echo TD-1 not found. Is it plugged in and switched on?
    pause
    exit /b 1
)

echo TD-1 found on MIDI input %MIDI_ID%. Press Ctrl+C to stop.
"%REPO%\.venv\Scripts\midi2vjoy.exe" -m %MIDI_ID% -c "%REPO%\td1_rockband.conf"
pause
