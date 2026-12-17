@echo off
setlocal
cd /d "%~dp0.."
echo Recover into a separate offline practice folder. Type 8773 in Reviewer code.cmd.
".venv\Scripts\python.exe" -m scripts.packet_review data/private-research/packet-recovered --recover-from data/private-research/packet-practice/backup.json --port 8773 --open
if errorlevel 1 pause
