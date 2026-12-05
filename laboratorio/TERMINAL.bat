@echo off
rem Abre o Ubuntu na pasta laboratorio\casos, pronto para rodar os casos com maned-run.
setlocal
title Laboratorio Maned - terminal
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"
rem o painel do navegador (PAINEL.bat) fica consultando as VMs e enche o log delas: fecha se estiver aberto
%WSL% -- pkill -f "python3 lab/painel.py" >nul 2>&1
%WSL% --cd "%~dp0casos" -- bash --rcfile ../lab/terminal.rc -i
