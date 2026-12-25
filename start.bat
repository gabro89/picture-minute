@echo off
cd /d "%~dp0"
title Picture Minute
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto run

rem 3.15 is too new: onnxruntime has no package for it yet. Change it in start.command and install.yml too.
set "PY="
for %%P in ("python" "py -3.14" "py -3.13" "py -3.12" "py -3.11") do if not defined PY (
  %%~P -c "import sys; sys.exit(not (3, 11) <= sys.version_info < (3, 15))" >nul 2>nul && set "PY=%%~P"
)
if not defined PY (
  echo Python 3.11, 3.12, 3.13 or 3.14 is needed. Get 3.14 from https://www.python.org/downloads/latest/python3.14/
  echo Tick "Add python.exe to PATH" in its installer, then start this file again.
  pause
  exit /b 1
)
%PY% -c "import cv2, numpy, PIL, pillow_heif, onnxruntime" >nul 2>nul
if not errorlevel 1 goto run

echo First start: preparing a private Python environment, this takes a few seconds...
%PY% -m venv .venv
if errorlevel 1 (
  pause
  exit /b 1
)
set "PY=.venv\Scripts\python.exe"

:run
%PY% start.py %*
if errorlevel 1 pause
