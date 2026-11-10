@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo ==========================================================
echo  📊 ПЕРЕВІРКА СТАТУСУ БОТА
echo ==========================================================
powershell -NoProfile -Command "$p = Get-Process pythonw,python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*Python313*' }; if ($p) { Write-Host '✅ Бот ПРАЦЮЄ у фоновому режимі! (PID: ' ($p.Id -join ', ') ')' -ForegroundColor Green } else { Write-Host '❌ Бот зараз НЕ запущений.' -ForegroundColor Red }"
echo.
echo 📝 Останні рядки з журналу (bot.log):
echo ----------------------------------------------------------
powershell -NoProfile -Command "if (Test-Path bot.log) { Get-Content bot.log -Tail 10 } else { 'Журнал bot.log ще не створено.' }"
echo ----------------------------------------------------------
echo.
pause
