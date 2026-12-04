@rem CONTEXT: Opens the submitted furnace monitor and starts its standalone process.
@echo off
setlocal
cd /d "%~dp0.."
if not exist "target\release\furnace-cell.exe" (
  call "monitor\Build demo.cmd"
  if errorlevel 1 goto failed
)
python "monitor\demo.py" %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo A bemutato inditasa sikertelen.
pause
exit /b 1
