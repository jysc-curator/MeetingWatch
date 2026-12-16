@echo off
setlocal
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m scripts.research_workbench --open
if errorlevel 1 pause
