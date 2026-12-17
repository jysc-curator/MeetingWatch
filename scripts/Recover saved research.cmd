@echo off
setlocal
cd /d "%~dp0.."
echo This opens a separate offline copy, including later assessments when saved.
echo The original library stays in place. Use port 8771 for a reviewer code.
".venv\Scripts\python.exe" -m scripts.research_workbench --watch data/private-research/salida-20261216 --library data/private-research/recovered --recover-from data/private-research/library/backup.json --port 8771 --open
if errorlevel 1 pause
