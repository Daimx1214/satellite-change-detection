@echo off
REM Satellite Image Change Detection - one-click setup + run (Windows)
REM Simple: double-click this file. Pehli dafa install hoga, phir app khulegi.
setlocal
cd /d "%~dp0"
title Satellite Change Detection

echo ============================================
echo  Satellite Image Change Detection
echo  Do satellite photos compare karke change
echo  dikhane wali app
echo ============================================
echo.

REM --- Python dhoondo: pehle "python", phir "py -3" ---
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    echo [ERROR] Python nahi mila.
    echo https://www.python.org/downloads/ se Python install karo
    echo aur install ke waqt "Add python.exe to PATH" lazmi tick karo.
    echo Phir is file ko dobara double-click karo.
    pause
    exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
    echo [ERROR] Python 3.10 ya us se naya chahiye. Tumhara version:
    %PY% --version
    pause
    exit /b 1
)
for /f "delims=" %%v in ('%PY% --version') do echo Python mil gaya: %%v
echo.

REM --- Virtual environment (app ki apni jagah) ---
if not exist ".venv\Scripts\python.exe" (
    echo Pehli dafa setup ho raha hai, thora wait karo...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Setup nahi ban saka. Is window ka screenshot bhej do.
        pause
        exit /b 1
    )
)

REM --- Install: agar wheels folder hai to OFFLINE, warna online ---
if exist "wheels\*.whl" (
    echo Offline install ho raha hai ^(internet ki zaroorat nahi^)...
    ".venv\Scripts\python.exe" -m pip install --no-index --find-links wheels -r requirements.txt
) else (
    echo Internet se install ho raha hai. Pehli dafa kuch minute lag sakte hain...
    echo Agar internet slow hai to ye khud dobara try karega, window band mat karna.
    ".venv\Scripts\python.exe" -m pip install --timeout 120 --retries 10 -r requirements.txt
)
if errorlevel 1 (
    echo.
    echo [ERROR] Install complete nahi hua. Aksar wajah slow internet hoti hai.
    echo Isi file ko dobara double-click karo - pehle download hui cheezen
    echo dobara download nahi hongi, wahi se aage barhega.
    echo Phir bhi na ho to is window ka screenshot bhej do.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  App khul rahi hai...
echo  Browser mein khud na khule to ye likho:
echo      http://localhost:8501
echo  Band karne ke liye is window mein Ctrl+C dabao.
echo ============================================
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
echo.
echo App band ho gayi hai. Dobara chalane ke liye is file ko double-click karo.
pause
endlocal
