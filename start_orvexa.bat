@echo off
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env" >nul
py -3 -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Dependency installation failed. Read the error above.
  pause
  exit /b 1
)
py -3 -m streamlit run app.py
pause
