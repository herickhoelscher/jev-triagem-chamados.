@echo off
rem Roda so a analise das etapas da PET (07_analise_etapas.mnd) e mostra o resultado. Nao precisa do worker.
setlocal
title Jev - analise das etapas
set "AQUI=%~dp0."
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh analisar
pause
exit /b 0
