@echo off
chcp 65001 >nul
title He Thong Quan Ly va Thong Ke Hoa Don Nuoc - Localhost Server
cd /d "%~dp0"

echo ============================================================
echo   HE THONG QUAN LY ^& THONG KE HOA DON NUOC - LOCALHOST
echo ============================================================
echo.

:: 1. Tu dong kiem tra va khoi tao/dong bo SQLite data.db tu thu muc input
echo [1/3] Kiem tra va dong bo co so du lieu SQLite data.db tu thu muc input...
where python >nul 2>&1
if not errorlevel 1 (
    python build_db.py
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        py build_db.py
    )
)

:: 2. Kiem tra va chon cong (Port) kha dung
set PORT=8000
netstat -ano | findstr /C:":%PORT% " >nul 2>&1
if not errorlevel 1 (
    echo [THONG BAO] Cong 8000 dang ban, tu dong doi sang cong 8080...
    set PORT=8080
    netstat -ano | findstr /C:":8080 " >nul 2>&1
    if not errorlevel 1 (
        echo [THONG BAO] Cong 8080 dang ban, tu dong doi sang cong 8888...
        set PORT=8888
    )
)

:: 3. Kiem tra moi truong chay (uu tien Python server.py, tiep den Node.js)
set SERVER_CMD=

where python >nul 2>&1
if not errorlevel 1 (
    if exist "server.py" (
        set SERVER_CMD=python server.py %PORT%
    ) else (
        set SERVER_CMD=python -m http.server %PORT%
    )
    goto :START_SERVER
)

where py >nul 2>&1
if not errorlevel 1 (
    if exist "server.py" (
        set SERVER_CMD=py server.py %PORT%
    ) else (
        set SERVER_CMD=py -m http.server %PORT%
    )
    goto :START_SERVER
)


where node >nul 2>&1
if not errorlevel 1 (
    set SERVER_CMD=npx --yes http-server -p %PORT% -c-1
    goto :START_SERVER
)

echo.
echo [LOI] Khong tim thay Python hoac Node.js tren he thong!
echo Ban can cai dat it nhat mot trong hai:
echo   - Python: https://www.python.org/downloads/
echo   - Node.js: https://nodejs.org/
echo.
pause
exit /b 1

:START_SERVER
echo.
echo [2/3] Dang khoi dong Web Server tai cong: %PORT%
echo [3/3] Dang tu dong mo trinh duyet...
echo.
echo ============================================================
echo   * URL truy cap : http://localhost:%PORT%
echo   * Thu muc goc  : %~dp0
echo   * Luu y        : Giu nguyen cua so nay khi dang dung website
echo   * De tat server: Nhan to hop phim [Ctrl + C] hoac tat cua so
echo ============================================================
echo.

:: Mo trinh duyet web mac dinh
start "" "http://localhost:%PORT%"

:: Chay web server
%SERVER_CMD%
