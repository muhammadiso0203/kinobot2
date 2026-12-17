@echo off
chcp 65001 >nul
title Kino bot - server
cd /d "%~dp0"
set "IP="
set "LOGIN="
set "SSHOPT=-o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30"

where ssh >nul 2>&1
if errorlevel 1 goto nossh

if exist server.txt for /f "usebackq tokens=1,2" %%a in ("server.txt") do (
  set "IP=%%a"
  set "LOGIN=%%b"
)
if defined IP goto menu

:ask
echo.
set "IP="
set "LOGIN="
set /p "IP=Server IP manzili: "
if not defined IP goto ask
set /p "LOGIN=Login [Enter bossangiz root]: "
if not defined LOGIN set "LOGIN=root"
>server.txt echo %IP% %LOGIN%

:menu
echo.
echo ==================================================
echo   Server: %LOGIN%@%IP%
echo ==================================================
echo   1 - Botni serverga o'rnatish yoki yangilash
echo   2 - Holati va oxirgi yozuvlar
echo   3 - Qayta yoqish
echo   4 - To'xtatish
echo   5 - Token yoki admin ID ni almashtirish
echo   6 - Boshqa server kiritish
echo   0 - Chiqish
echo.
set "C="
set /p "C=Raqamni yozing: "
if "%C%"=="1" goto install
if "%C%"=="2" goto status
if "%C%"=="3" goto restart
if "%C%"=="4" goto stop
if "%C%"=="5" goto token
if "%C%"=="6" goto ask
if "%C%"=="0" exit /b 0
goto menu

:install
if exist "data\kinobot.db" (
  2>nul (>>"data\kinobot.db" (call )) || goto running
)
echo.
echo Server paroli 2 marta so'raladi. Yozganingizda ekranda ko'rinmaydi, bu normal.
echo Birinchi safar bot tokeni va ID raqamingiz ham so'raladi.
echo.
set "PACK=%TEMP%\kinobot.tgz"
"%SystemRoot%\System32\tar.exe" -czf "%PACK%" --exclude=venv --exclude=__pycache__ --exclude=bot.log* --exclude=server.txt --exclude=.env .
if errorlevel 1 goto failed
scp %SSHOPT% "%PACK%" %LOGIN%@%IP%:kinobot.tgz
if errorlevel 1 (
  del "%PACK%" >nul 2>&1
  goto failed
)
del "%PACK%" >nul 2>&1
ssh -t %SSHOPT% %LOGIN%@%IP% "umask 077; rm -rf ~/kinobot_new; mkdir ~/kinobot_new; tar -xzf ~/kinobot.tgz -C ~/kinobot_new; if [ $(id -u) = 0 ]; then bash ~/kinobot_new/server_install.sh; else sudo bash ~/kinobot_new/server_install.sh; fi; R=$?; rm -rf ~/kinobot_new ~/kinobot.tgz; exit $R"
if errorlevel 1 goto failed
goto menu

:status
ssh -t %SSHOPT% %LOGIN%@%IP% "S=; [ $(id -u) = 0 ] || S=sudo; $S systemctl --no-pager -n 0 status kinobot; $S journalctl -u kinobot -n 25 --no-pager -o cat"
goto menu

:restart
ssh -t %SSHOPT% %LOGIN%@%IP% "S=; [ $(id -u) = 0 ] || S=sudo; $S systemctl restart kinobot && echo Qayta yoqildi."
goto menu

:stop
ssh -t %SSHOPT% %LOGIN%@%IP% "S=; [ $(id -u) = 0 ] || S=sudo; $S systemctl stop kinobot && echo Toxtatildi."
goto menu

:token
ssh -t %SSHOPT% %LOGIN%@%IP% "S=; [ $(id -u) = 0 ] || S=sudo; $S test -f /opt/kinobot/server_install.sh && $S bash /opt/kinobot/server_install.sh token || echo Amal bajarilmadi. Bot ornatilmagan bolsa, avval 1 ni tanlang."
goto menu

:running
echo.
echo Bot hozir shu kompyuterda ishlayapti. Avval start.bat oynasini yoping, keyin 1 ni qaytadan bosing.
goto menu

:failed
echo.
echo BO'LMADI. Yuqoridagi yozuvni o'qing: IP, login yoki parol xato bo'lishi mumkin.
goto menu

:nossh
echo Kompyuteringizda OpenSSH topilmadi.
echo Sozlamalar - Ilovalar - Qo'shimcha komponentlar bo'limidan "OpenSSH Client" ni o'rnating.
pause
