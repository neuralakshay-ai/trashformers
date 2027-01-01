@echo off
rem Double-click this file to start Trashformers and open it in the browser.
title Trashformers app - keep this window open
cd /d "%~dp0"

rem Already running? Then only open the browser.
netstat -ano | findstr /c:"127.0.0.1:5000 " | findstr /c:"LISTENING" >nul
if not errorlevel 1 (
    start "" http://127.0.0.1:5000
    exit /b
)

echo Starting Trashformers. Keep this window open. Closing it stops the app.
rem Open the browser after 5 seconds, when the app is ready
start "" /min cmd /c "ping -n 6 127.0.0.1 >nul & start http://127.0.0.1:5000"
python app.py
echo.
echo The app has stopped. If you see an error above, check .env and that MySQL is running.
pause
