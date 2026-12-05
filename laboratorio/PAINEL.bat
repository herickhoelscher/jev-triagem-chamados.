@echo off
rem Painel ao vivo do laboratorio: as 3 VMs e o caminho de cada conta, em http://localhost:8809
rem Se o worker1 e o worker2 nao responderem, sobe o laboratorio antes (o JEV_ABRIR.bat tambem sobe as VMs).
rem Deixe esta janela aberta enquanto usa o painel; para fechar, feche a janela.
setlocal
title Laboratorio Maned - painel ao vivo
set "AQUI=%~dp0."
set "WSL=wsl.exe -d Ubuntu-22.04"
%WSL% -- true >nul 2>&1 || set "WSL=wsl.exe"

rem leva os casos e scripts desta pasta para o Ubuntu (~/maned-lang-docs/laboratorio)
%WSL% --cd "%AQUI%" -- bash lab/sincroniza.sh

rem as VMs precisam estar no ar e com os nomes worker1 e worker2 (antes elas se chamavam rex e bob)
%WSL% -- bash -c "curl -s -m 2 http://10.0.0.21:4780/api/status | grep -q worker1 && curl -s -m 2 http://10.0.0.22:4780/api/status | grep -q worker2"
if errorlevel 1 (
  echo O worker1 e o worker2 nao responderam: subindo o laboratorio...
  rem xlm com 8 GB e 4 nucleos, o tamanho que o Jev usa
  %WSL% -u root --cd "%AQUI%" -- env RAM_XLM=8192 SMP_XLM=4 bash lab/instalar_wsl.sh subir
)
rem o painel le os logs seriais e tira a foto da tela de cada VM pelo monitor do QEMU, que o root criou so para ele
%WSL% -u root -- bash -c "chmod -f a+r $(getent passwd 1000 | cut -d: -f6)/maned-lang-docs/laboratorio/lab/estado/*-serial.log; chown -f 1000 /tmp/worker1.mon /tmp/worker2.mon /tmp/xlm.mon; true"
rem se o painel ja estava aberto (outra janela), fecha o antigo antes de abrir o novo
%WSL% -- pkill -f "python3 lab/painel.py" >nul 2>&1
start "" cmd /c "timeout /t 3 >nul & start http://localhost:8809"
%WSL% --cd "%AQUI%" -- python3 lab/painel.py
pause
