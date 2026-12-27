@echo off
setlocal
if not exist "%~dp0runtime\ready" (
  echo Run install.ps1 first.
  exit /b 2
)
"%~dp0runtime\python.exe" -X utf8 "%~dp0highlights.py" %*
exit /b %errorlevel%
