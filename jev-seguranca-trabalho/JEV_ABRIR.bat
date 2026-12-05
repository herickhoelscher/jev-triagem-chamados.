@echo off
rem Liga as 3 VMs (cada uma na sua janela) e abre o Jev (interface em http://localhost:8808).
rem   JEV_ABRIR.bat                         usa o worker XLM-R do laboratorio (VM xlm neste PC)
rem   JEV_ABRIR.bat IP USUARIO SENHA        usa a maquina do professor como worker
setlocal
title Jev - PET em espaco confinado
set "AQUI=%~dp0."
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"

if "%~1"=="" (
  %WSL% --cd "%AQUI%" -- bash jev_wsl.sh laboratorio
  rem TELA=1: cada VM (worker1, worker2, xlm) abre numa janela com a tela dela
  %WSL% -u root --cd "%AQUI%" -- env TELA=1 bash jev_wsl.sh worker
  %WSL% -u root --cd "%AQUI%" -- bash jev_wsl.sh disco
  %WSL% --cd "%AQUI%" -- bash jev_wsl.sh provisionar
) else (
  %WSL% --cd "%AQUI%" -- bash jev_wsl.sh professor %1 %2 %3
)
start "" cmd /c "timeout /t 6 >nul & start http://localhost:8808"
%WSL% --cd "%AQUI%" -- bash jev_wsl.sh interface
pause
