@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Iconic - creazione installer
if not exist "build\dist\Iconic\Iconic.exe" (
  echo Non trovo build\dist\Iconic\Iconic.exe. Crea prima l'EXE con Crea-EXE.bat.
  pause
  exit /b 1
)
call :trova
if "%ISCC%"=="" (
  echo Inno Setup non e' installato. Provo a installarlo...
  winget install -e --id JRSoftware.InnoSetup --silent --accept-source-agreements --accept-package-agreements
  call :trova
)
if "%ISCC%"=="" (
  echo.
  echo Non riesco a installarlo da solo. Scaricalo da https://jrsoftware.org/isdl.php, installalo e rilancia questo file.
  pause
  exit /b 1
)
for /f %%v in ('build\venv\Scripts\python.exe -c "import iconic; print(iconic.VERSION)"') do set VER=%%v
if "%VER%"=="" set VER=1.0
echo Creo l'installer di Iconic %VER%...
"%ISCC%" /DAppVersion=%VER% tools\Iconic.iss
if errorlevel 1 (
  echo.
  echo Qualcosa non ha funzionato. Copia il testo di errore qui sopra e mandamelo.
  pause
  exit /b 1
)
echo.
echo FATTO. Trovi Iconic-%VER%-Setup.exe nella cartella Versioni.
pause
exit /b 0

:trova
rem Inno Setup can be installed for all users or only for the current user
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
exit /b 0
