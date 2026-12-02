@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" if exist ".venv\.archive-essentials-v5" exit /b 0
call :setup > "%~dp0startup.log" 2>&1
exit /b %errorlevel%
:setup
if not exist ".venv\Scripts\pythonw.exe" (
  py -3 -m venv .venv
  if errorlevel 1 python -m venv .venv
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -c "import importlib.metadata as m; m.version('PySide6-Essentials'); import py7zr; from Crypto.Cipher import AES; import pyctr; from core import wua_zstd; wua_zstd()" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt
  if errorlevel 1 exit /b 1
)
rem The application only uses Qt Core, Gui and Widgets. Remove unused add-ons in its private venv.
".venv\Scripts\python.exe" -m pip uninstall -y PySide6 PySide6-Addons
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -c "from PySide6.QtWidgets import QApplication; from PySide6.QtCore import Qt; import py7zr; from Crypto.Cipher import AES; import pyctr; from core import wua_zstd; wua_zstd()"
if errorlevel 1 exit /b 1
> ".venv\.archive-essentials-v5" echo ready
exit /b 0
