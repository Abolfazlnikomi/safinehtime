@echo off
setlocal
cd /d "%~dp0"
set "PGCTL=.local-pg\node_modules\@embedded-postgres\windows-x64\native\bin\pg_ctl.exe"
if not exist "%PGCTL%" (
    echo Local PostgreSQL is not installed. See DATABASE.md.
    exit /b 1
)
python -c "import socket; socket.create_connection(('127.0.0.1',5432),1).close()" 2>nul
if not errorlevel 1 exit /b 0
"%PGCTL%" -D .local-pg\data -l .local-pg\server.log start
