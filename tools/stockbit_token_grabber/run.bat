@echo off
REM Stockbit token auto-grabber — run via Task Scheduler (at logon + midday).
cd /d "%~dp0"
"C:\Python312\python.exe" grab_token.py >> grab.log 2>&1
