@echo off
rem Mede os vetores do XLM-R dos relatos do corpus e das descricoes candidatas (resultados\vetores)
rem e escolhe as descricoes de cada resposta pelo acerto (resultados\vetores\escolha.txt).
rem Prepara o projeto, sobe o worker XLM-R do laboratorio e espera ele ficar pronto antes.
setlocal
title Jev - vetores
set "AQUI=%~dp0."
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh preparar || goto :falhou
%WSL% -u root --cd "%AQUI%" -- bash jev_wsl.sh worker || goto :falhou
%WSL% -u root --cd "%AQUI%" -- bash jev_wsl.sh disco || goto :falhou
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh provisionar || goto :falhou
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh vetores || goto :falhou
echo.
echo Pronto: resultados\vetores\escolha.txt
exit /b 0

:falhou
echo.
echo Parou com erro. O registro esta em resultados\instalacao.txt
pause
exit /b 1
