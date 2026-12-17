@echo off
setlocal
cd /d "%~dp0.."
echo Offline packet practice. Type 8772 in Reviewer code.cmd to sign in.
".venv\Scripts\python.exe" -m scripts.packet_review data/private-research/packet-practice --evidence data/private-research/packet-samples/evidence.json --port 8772 --open
if errorlevel 1 pause
