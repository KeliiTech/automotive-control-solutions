@echo off
REM ACS Tuner desktop app - Windows launcher (runs from source).
REM For the packaged build, just run ACS-Tuner.exe instead.
setlocal
set HERE=%~dp0
set TUNER=%HERE%..
set PY=
if exist "%TUNER%\.venv\Scripts\python.exe" set PY=%TUNER%\.venv\Scripts\python.exe
if not defined PY (
  where py >nul 2>nul && set PY=py -3
)
if not defined PY (
  where python >nul 2>nul && set PY=python
)
if not defined PY (
  echo Python 3 is needed to run the ACS Tuner app.
  echo Install Python from https://www.python.org/downloads/ - tick "Add to PATH".
  pause
  exit /b 1
)
%PY% "%HERE%acs_app.py" %*
