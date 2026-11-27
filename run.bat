@echo off
setlocal
set "PYTHONPATH=%~dp0src;%PYTHONPATH%"
python "%~dp0src\main.py" %*
