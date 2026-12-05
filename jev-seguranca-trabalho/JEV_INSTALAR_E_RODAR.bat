@echo off
rem Jev (System One) para a PET em espaco confinado: instala, prepara o worker XLM-R,
rem treina e avalia, e abre a interface no navegador. Nao pede senha.
rem Pre-requisitos: virtualizacao ligada na BIOS e o laboratorio\INSTALAR_E_RODAR.bat ja rodado uma vez.
rem A primeira vez baixa o modelo (1,85 GB) e leva alguns minutos a mais.
setlocal
title Jev - instalacao e treino
set "AQUI=%~dp0."
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"
%WSL% -- true >nul 2>&1 || goto :sem_wsl

%WSL% -u root --cd "%AQUI%" -- bash jev_wsl.sh pacotes || goto :falhou
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh preparar || goto :falhou
%WSL% -u root --cd "%AQUI%" -- bash jev_wsl.sh worker || goto :falhou
%WSL% -u root --cd "%AQUI%" -- bash jev_wsl.sh disco || goto :falhou
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh provisionar || goto :falhou
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh avaliar
echo.
echo Abrindo a interface em http://localhost:8808 (deixe esta janela aberta enquanto usa)
start "" cmd /c "timeout /t 6 >nul & start http://localhost:8808"
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh interface
pause
exit /b 0

:falhou
echo.
echo Parou com erro. O registro esta em jev-seguranca-trabalho\resultados\instalacao.txt
pause
exit /b 1

:sem_wsl
echo.
echo O Ubuntu (WSL2) nao conseguiu ligar. Confira se a virtualizacao (SVM Mode) esta ligada na BIOS.
pause
exit /b 1
