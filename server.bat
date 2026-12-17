@echo off
chcp 65001 >nul
title Kino bot 2 - server
cd /d "%~dp0"
set "IP="
set "LOGIN="
set "REPO=https://github.com/muhammadiso0203/kinobot2.git"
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
echo   1 - GitHub'dan o'rnatish yoki yangilash
echo   2 - Holati va oxirgi yozuvlar
echo   3 - Qayta yoqish
echo   4 - To'xtatish
echo   5 - Token yoki admin ID ni almashtirish
echo   6 - Kompyuterdagi bazani serverga ko'chirish
echo   7 - Serverga kirish [terminal]
echo   8 - Boshqa server kiritish
echo   0 - Chiqish
echo.
set "C="
set /p "C=Raqamni yozing: "
if "%C%"=="1" goto install
if "%C%"=="2" goto status
if "%C%"=="3" goto restart
if "%C%"=="4" goto stop
if "%C%"=="5" goto token
if "%C%"=="6" goto data
if "%C%"=="7" goto shell
if "%C%"=="8" goto ask
if "%C%"=="0" exit /b 0
goto menu

:install
echo.
echo Server paroli so'raladi. Yozganingizda ekranda ko'rinmaydi, bu normal.
echo Birinchi safar bot tokeni va ID raqamingiz ham so'raladi.
echo.
ssh -t %SSHOPT% %LOGIN%@%IP% "S=; [ $(id -u) = 0 ] || S=sudo; if command -v kinobot2 >/dev/null; then kinobot2 update; else command -v git >/dev/null || { $S apt-get update -qq; $S apt-get install -y -qq git; }; { [ -d ~/kinobot2 ] && git -C ~/kinobot2 pull --ff-only || git clone %REPO% ~/kinobot2; } && bash ~/kinobot2/server_install.sh; fi"
if errorlevel 1 goto failed
goto menu

:status
ssh -t %SSHOPT% %LOGIN%@%IP% "kinobot2 status"
if errorlevel 1 goto failed
goto menu

:restart
ssh -t %SSHOPT% %LOGIN%@%IP% "kinobot2 restart"
if errorlevel 1 goto failed
goto menu

:stop
ssh -t %SSHOPT% %LOGIN%@%IP% "kinobot2 stop"
if errorlevel 1 goto failed
goto menu

:token
ssh -t %SSHOPT% %LOGIN%@%IP% "kinobot2 token"
if errorlevel 1 goto failed
goto menu

:shell
ssh -t %SSHOPT% %LOGIN%@%IP%
goto menu

:data
if not exist "data\kinobot.db" (
  echo.
  echo Bu kompyuterda baza topilmadi.
  goto menu
)
2>nul (>>"data\kinobot.db" (call )) || goto running
echo.
echo Kompyuterdagi kino, kanal va foydalanuvchilar serverga qo'yiladi.
echo Serverdagi hozirgi baza o'chmaydi, alohida papkaga olib qo'yiladi.
set "Y="
set /p "Y=Davom etamizmi? [ha/yoq]: "
if /i not "%Y%"=="ha" goto menu
echo Server paroli 2 marta so'raladi.
set "PACK=%TEMP%\kinobot_data.tgz"
"%SystemRoot%\System32\tar.exe" -czf "%PACK%" --exclude=bot.log* --exclude=backup.db -C data .
if errorlevel 1 goto failed
scp %SSHOPT% "%PACK%" %LOGIN%@%IP%:kinobot_data.tgz
if errorlevel 1 (
  del "%PACK%" >nul 2>&1
  goto failed
)
del "%PACK%" >nul 2>&1
ssh -t %SSHOPT% %LOGIN%@%IP% "umask 077; rm -rf ~/kb_data; mkdir ~/kb_data; tar -xzf ~/kinobot_data.tgz -C ~/kb_data; kinobot2 data ~/kb_data; R=$?; rm -rf ~/kb_data ~/kinobot_data.tgz; exit $R"
if errorlevel 1 goto failed
goto menu

:running
echo.
echo Bot hozir shu kompyuterda ishlayapti. Avval start.bat oynasini yoping, keyin qaytadan urinib ko'ring.
goto menu

:failed
echo.
echo BO'LMADI. Yuqoridagi yozuvni o'qing: IP, login yoki parol xato,
echo yoki bot serverga hali o'rnatilmagan bo'lishi mumkin [avval 1 ni tanlang].
goto menu

:nossh
echo Kompyuteringizda OpenSSH topilmadi.
echo Sozlamalar - Ilovalar - Qo'shimcha komponentlar bo'limidan "OpenSSH Client" ni o'rnating.
pause
