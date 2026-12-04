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
  gh release create v%VER% "%TMPD%\Iconic-Setup.exe" "%TMPD%\Iconic-Windows.zip" --title "Iconic %VER%" --generate-notes
) else (
  gh release upload v%VER% "%TMPD%\Iconic-Setup.exe" "%TMPD%\Iconic-Windows.zip" --clobber
)
if errorlevel 1 goto errore
rmdir /s /q "%TMPD%"
echo.
echo FATTO. Il sito si aggiorna da solo in un paio di minuti.
pause
exit /b 0

:errore
echo.
echo Qualcosa non ha funzionato. Copia il testo di errore qui sopra e mandamelo.
pause
exit /b 1
