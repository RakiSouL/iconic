@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Iconic - debug
net session >nul 2>&1
if errorlevel 1 (
  echo Chiedo i permessi di amministratore...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo Iconic in modalita debug: gli errori compaiono in questa finestra.
echo.
py main.py
echo.
echo Iconic si e' chiuso. Se vedi un errore qui sopra, copialo e mandamelo.
echo Gli errori vengono salvati anche in %APPDATA%\Iconic\errors.txt
pause
