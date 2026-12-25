@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" set "PATH=%CD%\.venv\Scripts;%PATH%"
python -c "import threading,webbrowser,server; threading.Timer(2,webbrowser.open,args=['http://127.0.0.1:5182/']).start(); server.app.run(port=5182)"
