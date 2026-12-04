@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv
  if errorlevel 1 goto error
  .venv\Scripts\python.exe -m pip install -r requirements-demo.txt
  if errorlevel 1 goto error
)
.venv\Scripts\python.exe -m streamlit run app.py
goto end
:error
echo Please install Python 3.12 and check your internet connection.
pause
:end
