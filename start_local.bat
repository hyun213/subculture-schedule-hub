@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/2] 최신 게임 일정 수집 중...
C:\Users\byeng\AppData\Local\Programs\Python\Python310\python.exe scripts\collect.py
echo [2/2] 로컬 웹 서버 시작 중 (http://127.0.0.1:8000)...
start "" http://127.0.0.1:8000
C:\Users\byeng\AppData\Local\Programs\Python\Python310\python.exe -m http.server 8000 --bind 127.0.0.1 --directory docs
pause
