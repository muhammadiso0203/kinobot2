@echo off
chcp 65001 >nul
set PYTHONUTF8=1
title Kino bot
cd /d "%~dp0"

set PY=
py -3 --version >nul 2>&1 && set PY=py -3
if not defined PY python --version >nul 2>&1 && set PY=python
if not defined PY (
  echo Python topilmadi. https://www.python.org/downloads/ dan o'rnating.
  echo O'rnatishda "Add python.exe to PATH" belgisini qo'ying.
  pause
  exit /b 1
)

if not exist "venv\Scripts\python.exe" (
  echo Birinchi ishga tushirish: kerakli kutubxonalar o'rnatilmoqda...
  %PY% -m venv venv
)
if not exist "venv\ok.txt" (
  "venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo Kutubxonalar o'rnatilmadi. Internetni tekshirib, qaytadan urinib ko'ring.
    pause
    exit /b 1
  )
  echo ok> "venv\ok.txt"
)

"venv\Scripts\python.exe" bot.py
echo.
echo Bot to'xtadi.
pause
