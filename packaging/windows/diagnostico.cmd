@echo off
"%~dp0afm.exe" diagnostico "%~dp0diagnostico.txt"
echo.
echo El informe quedo en %~dp0diagnostico.txt
pause
