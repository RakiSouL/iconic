@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Iconic - pubblicazione su GitHub
rem Pubblica una nuova versione: carica il codice su GitHub e crea la release con installer e zip.
rem Prima: alza VERSION in iconic\__init__.py, poi Crea-EXE.bat e Crea-Setup.bat.
where git >nul 2>&1 || (echo Manca git. & pause & exit /b 1)
where gh >nul 2>&1 || (echo Manca GitHub CLI: installalo con  winget install GitHub.cli  e fai  gh auth login & pause & exit /b 1)
for /f %%v in ('py -c "import iconic; print(iconic.VERSION)"') do set VER=%%v
set SETUP=%~dp0..\Versioni\Iconic-%VER%-Setup.exe
set ZIP=%~dp0..\Versioni\Iconic-%VER%-Windows.zip
if not exist "%SETUP%" (echo Non trovo Versioni\Iconic-%VER%-Setup.exe: lancia prima Crea-EXE.bat e Crea-Setup.bat. & pause & exit /b 1)
if not exist "%ZIP%" (echo Non trovo Versioni\Iconic-%VER%-Windows.zip: lancia prima Crea-EXE.bat. & pause & exit /b 1)

echo Pubblico Iconic %VER%: codice, sito e release v%VER%.
echo Premi un tasto per continuare o chiudi la finestra per annullare.
pause >nul

cd ..
git add -A
git commit -m "Iconic %VER%"
git push
if errorlevel 1 goto errore

rem nomi fissi, cosi' il link "ultima versione" del sito funziona sempre
set TMPD=%TEMP%\iconic-release
if exist "%TMPD%" rmdir /s /q "%TMPD%"
mkdir "%TMPD%"
copy /y "%SETUP%" "%TMPD%\Iconic-Setup.exe" >nul
copy /y "%ZIP%" "%TMPD%\Iconic-Windows.zip" >nul
gh release view v%VER% >nul 2>&1
if errorlevel 1 (
  gh release create v%VER% --title "Iconic %VER%" --generate-notes
  if errorlevel 1 goto errore
)
rem --clobber toglie prima i file vecchi: se il caricamento si ferma a meta' la release resta vuota
rem e i download del sito danno 404. Per questo riprova fino a 3 volte e alla fine controlla.
set TRY=0
:carica
set /a TRY+=1
gh release upload v%VER% "%TMPD%\Iconic-Setup.exe" "%TMPD%\Iconic-Windows.zip" --clobber
if not errorlevel 1 goto controlla
if %TRY% lss 3 (
  echo Caricamento non riuscito, riprovo fra 10 secondi ^(%TRY% di 3^)...
  timeout /t 10 /nobreak >nul
  goto carica
)
goto vuota

:controlla
set /a NA=0
for /f %%n in ('gh release view v%VER% --json assets --jq ".assets | length"') do set /a NA=%%n 2>nul
if %NA% lss 2 goto vuota
rmdir /s /q "%TMPD%"
echo.
echo FATTO. Il sito si aggiorna da solo in un paio di minuti.
pause
exit /b 0

:vuota
echo.
echo ATTENZIONE: la release v%VER% e' rimasta senza installer o zip, quindi i download del sito danno errore.
echo Controlla la connessione e rilancia subito Pubblica.bat: ricarica i file.
pause
exit /b 1

:errore
echo.
echo Qualcosa non ha funzionato. Copia il testo di errore qui sopra e mandamelo.
pause
exit /b 1
