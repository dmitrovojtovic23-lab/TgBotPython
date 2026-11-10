@echo off
chcp 65001 > nul
cd /d "%~dp0"

echo [1/2] Перевірка та зупинка старих копій бота...
powershell -NoProfile -Command "Get-Process pythonw,python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*Python313*' } | Stop-Process -Force -ErrorAction SilentlyContinue"

echo [2/2] Запуск бота у фоновому режимі (pythonw)...
start "" "C:\Users\Дмитро\AppData\Local\Programs\Python\Python313\pythonw.exe" main.py

echo.
echo =====================================================================
echo  ✅ БОТ УСПІШНО ЗАПУЩЕНИЙ У ФОНІ!
echo  Ви можете СПОКІЙНО ЗАКРИВАТИ VS Code або це вікно.
echo  Бот залишатиметься активним та відповідатиме в Telegram 24/7.
echo.
echo  Логи роботи пишуться у файл: bot.log
echo =====================================================================
echo.
timeout /t 5 > nul
