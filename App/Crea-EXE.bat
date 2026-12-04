@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Iconic - creazione EXE
if not exist main.py (
  echo Metti questo file nella cartella App di Iconic, dove c'e main.py.
  pause
  exit /b 1
)
set OUT=%~dp0..\Versioni

reg query "HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Installed >nul 2>&1
if errorlevel 1 (
  echo [1/5] Installo il runtime Visual C++...
  winget install -e --id Microsoft.VCRedist.2015+.x64 --silent --accept-source-agreements --accept-package-agreements >nul 2>&1
) else (
  echo [1/5] Runtime Visual C++ gia' presente.
)

echo [2/5] Preparo l'ambiente Python della build, la prima volta ci vuole qualche minuto...
if not exist build\venv\Scripts\python.exe (
  py -m venv build\venv
  if errorlevel 1 goto errore
)
set PY=build\venv\Scripts\python.exe
%PY% -m pip install --upgrade pip >nul
%PY% -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto errore

echo [3/5] Controllo che Qt funzioni...
%PY% -c "from PySide6.QtWidgets import QApplication; print('Qt OK')"
if errorlevel 1 (
  echo.
  echo Qt non parte: installa il Visual C++ Redistributable x64, riavvia il PC e rilancia questo file.
  echo https://aka.ms/vs/17/release/vc_redist.x64.exe
  pause
  exit /b 1
)
for /f %%v in ('%PY% -c "import iconic; print(iconic.VERSION)"') do set VER=%%v

echo [4/5] Creo Iconic.exe %VER%...
if exist build\work rmdir /s /q build\work
if exist build\dist rmdir /s /q build\dist
%PY% -m PyInstaller --noconfirm --clean --windowed --uac-admin --name Iconic ^
  --icon "%CD%\assets\logo.ico" --add-data "%CD%\assets;assets" --collect-submodules iconic ^
  --workpath build\work --distpath build\dist --specpath build ^
  main.py
if errorlevel 1 goto errore

rem Qt parts Iconic does not use: Virtual Keyboard (GPL only) and Quick, QML and PDF, which only serve it
set QT=build\dist\Iconic\_internal\PySide6
for %%f in (Qt6VirtualKeyboard.dll Qt6Quick.dll Qt6Qml.dll Qt6QmlModels.dll Qt6QmlMeta.dll Qt6QmlWorkerScript.dll Qt6Pdf.dll plugins\imageformats\qpdf.dll) do (
  if exist "%QT%\%%f" del /q "%QT%\%%f"
)
if exist "%QT%\plugins\platforminputcontexts" rmdir /s /q "%QT%\plugins\platforminputcontexts"
rem licenses of Iconic and of the libraries inside the EXE
xcopy /e /i /q /y licenses build\dist\Iconic\licenses >nul
if exist ..\LICENSE copy /y ..\LICENSE build\dist\Iconic\LICENSE.txt >nul

echo [5/5] Creo lo zip in Versioni...
if not exist "%OUT%" mkdir "%OUT%"
powershell -NoProfile -Command "Compress-Archive -Path 'build\dist\Iconic' -DestinationPath '%OUT%\Iconic-%VER%-Windows.zip' -Force"
if errorlevel 1 goto errore

echo.
echo FATTO.
echo   Programma:  App\build\dist\Iconic\Iconic.exe  (non spostarlo fuori dalla sua cartella)
echo   Zip:        Versioni\Iconic-%VER%-Windows.zip
echo Per l'installer lancia Crea-Setup.bat.
pause
exit /b 0

:errore
echo.
echo Qualcosa non ha funzionato. Copia il testo di errore qui sopra e mandamelo.
pause
exit /b 1
