@echo off
rem Roda os casos do laboratorio um a um, neste terminal: mostra o codigo, Enter roda, Enter vai para o proximo.
rem As VMs precisam estar ligadas (JEV_ABRIR.bat). Este .bat nao reinicia nada.
rem   CASOS.bat              os casos da apresentacao: 04 07 08 11
rem   CASOS.bat 04 08        so os escolhidos
setlocal
title Laboratorio Maned - casos
set "AQUI=%~dp0."
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"
rem o painel do navegador (PAINEL.bat) fica consultando as VMs e enche o log delas: fecha se estiver aberto
%WSL% -- pkill -f "python3 lab/painel.py" >nul 2>&1
if "%~1"=="" (
  %WSL% --cd "%AQUI%" -- bash casos/apresentar.sh 04 07 08 11
) else (
  %WSL% --cd "%AQUI%" -- bash casos/apresentar.sh %*
)
pause
