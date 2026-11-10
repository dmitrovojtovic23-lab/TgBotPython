@echo off
chcp 65001 > nul
echo Зупинка фонового процесу бота...
powershell -NoProfile -Command "Get-Process pythonw,python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*Python313*' } | Stop-Process -Force -ErrorAction SilentlyContinue"
echo.
echo ==========================================================
echo  🛑 Бот успішно зупинений!
echo ==========================================================
echo.
timeout /t 3 > nul
