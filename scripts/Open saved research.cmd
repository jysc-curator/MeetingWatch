@echo off
setlocal
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m scripts.research_workbench --watch data/private-research/salida-20261216 --library data/private-research/library --live --follow-up --watch-packets --port 8770 --open
if errorlevel 1 pause
