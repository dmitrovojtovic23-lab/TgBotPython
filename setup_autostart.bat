@echo off
chcp 65001 > nul
cd /d "%~dp0"

echo Додавання бота в автозавантаження Windows...

set "TARGET_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT_PATH=%TARGET_DIR%\Telegram_AI_Bot.lnk"
set "VBS_SCRIPT=%~dp0start_invisible.vbs"

powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut('%SHORTCUT_PATH%'); $s.TargetPath = '%VBS_SCRIPT%'; $s.WorkingDirectory = '%~dp0'; $s.Save()"

echo.
echo =====================================================================
echo  ✅ БОТ ДОДАНИЙ В АВТОЗАВАНТАЖЕННЯ WINDOWS!
echo  Тепер при кожному включенні комп'ютера бот запускатиметься сам у фоні.
echo  Вам взагалі не потрібно відкривати VS Code.
echo =====================================================================
echo.
pause
