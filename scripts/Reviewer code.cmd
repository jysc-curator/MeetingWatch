@echo off
setlocal
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m scripts.reviewer_access --choose
pause
