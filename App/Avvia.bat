@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Iconic
py -c "import PySide6, psutil" >nul 2>&1
if errorlevel 1 (
  echo Installo le librerie, solo la prima volta...
  py -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo Installazione non riuscita: controlla la connessione e che Python sia installato, poi riprova.
    pause
    exit /b 1
  )
)
echo Avvio Iconic... se non succede nulla, usa Debug.bat
py main.py
