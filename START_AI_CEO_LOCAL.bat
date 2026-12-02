@echo off
setlocal DisableDelayedExpansion
title Start AI-CEO - lightweight local mode
cd /d "%~dp0" || goto :failure
where py >nul 2>nul
if errorlevel 1 goto :python
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if errorlevel 1 goto :python
py -3 -m aiceo.desktop_launch start --mode local
goto :result
:python
where python >nul 2>nul
if errorlevel 1 goto :missing
python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if errorlevel 1 goto :missing
python -m aiceo.desktop_launch start --mode local
:result
set "EXIT_CODE=%ERRORLEVEL%"
if "%EXIT_CODE%"=="0" exit /b 0
echo.
echo AI-CEO did not complete successfully. Read the message above.
pause
exit /b %EXIT_CODE%
:missing
echo Install Python 3.11 or newer from python.org and enable the Windows Python launcher or PATH option.
:failure
pause
exit /b 2
