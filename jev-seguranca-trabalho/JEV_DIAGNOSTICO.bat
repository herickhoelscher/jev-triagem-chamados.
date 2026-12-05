@echo off
rem Salva um retrato do worker XLM-R (tela, log, disco) em resultados\diagnostico.
setlocal
title Jev - diagnostico
set "AQUI=%~dp0."
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"
%WSL% -u root --cd "%AQUI%" -- bash jev_wsl.sh diagnostico
exit /b 0
