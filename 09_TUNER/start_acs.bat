@echo off
REM ACS Tuner Console - start script (Windows)
REM Double-click this file to start the console.
cd /d %~dp0

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  py -3 ui\server.py --open
  goto :done
)
where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python ui\server.py --open
  goto :done
)

echo Python 3 was not found on this computer.
echo Install it free from https://www.python.org/downloads/
echo IMPORTANT: tick the box "Add Python to PATH" during install.
echo Then double-click this file again.
pause

:done
