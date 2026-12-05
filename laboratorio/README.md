# Laboratorio Maned com varias maquinas

Controlador Linux com o toolchain Maned 0.4.3 e workers Bark (worker1, worker2 e xlm) em VMs QEMU,
numa rede local propria (10.0.0.0/24). Todo o calculo esta em `.mnd`; os scripts de shell e
Python daqui so montam a rede e ligam as maquinas.

| Pasta ou arquivo | O que tem |
|---|---|
| `INSTALAR_E_RODAR.bat` | instala tudo no Ubuntu (WSL2) deste PC e roda os 13 casos |
| `APRESENTAR.bat` | sobe o laboratorio com a tela de cada worker numa janela e roda os casos um a um |
| `PAINEL.bat` | painel ao vivo no navegador (http://localhost:8809): as 3 VMs, o caminho de cada conta e o resultado de cada maquina |
| `casos/` | os 12 programas `.mnd`, `rodar_todos.sh` (roda e confere os 13 casos) e `apresentar.sh` (caso a caso) |
| `lab/` | `painel.py`, `sincroniza.sh`, `instalar_wsl.sh`, `subir_lab.sh`, `parar_lab.sh`, `apresentar_wsl.sh`, `dnsmasq.conf`, `digitar_na_vm.py`, `foto_da_tela.py`, `bark.env.exemplo` |
| `saidas/` | a saida real de cada caso, o status do worker XLM-R e os logs seriais de worker1, worker2 e xlm |
| `telas/` | a tela de cada worker (worker1, worker2, xlm) |
| `saidas_pc/` | criada pelo `INSTALAR_E_RODAR.bat`: o registro da instalacao e as saidas da rodada no seu PC |

## Rodar no seu PC (Windows)

1. **Ligue a virtualizacao na BIOS** (so precisa uma vez). ASUS TUF B450M: tecla Del no boot,
   F7 (Advanced Mode), Advanced > CPU Configuration > SVM Mode = Enabled, F10 para salvar.
   Sem isso o Ubuntu (WSL2) nao liga: ele mostra "verifique se a virtualizacao esta habilitada no BIOS".
2. **Clique duas vezes em `INSTALAR_E_RODAR.bat`.** Ele usa o Ubuntu 22.04 do WSL e nao pede senha:
   as etapas de administrador rodam com `wsl -u root`. A primeira rodada baixa os pacotes do QEMU e
   as imagens da Maned. No fim deve aparecer `RESULTADO: todos os casos passaram`.
3. **Para apresentar, clique duas vezes em `APRESENTAR.bat`.** Abre uma janela com a tela de cada
   worker e mostra caso por caso: o codigo, Enter para rodar, Enter para o proximo.
   Se as janelas nao abrirem, os casos rodam do mesmo jeito, sem elas.
4. **Para mostrar no navegador, clique duas vezes em `PAINEL.bat`.** Abre http://localhost:8809 com
   o PC e as 3 VMs. Escolha um caso (04, 07, 08 e 10 sao os melhores para mostrar as maquinas) e
   clique em Rodar: o painel roda o `maned-run --verify` de verdade, anima o caminho da conta
   (PC para a VM e de volta), mostra o resultado de cada maquina, o `verify: PASS` (o PC refez a
   conta sozinho e deu igual, bit a bit) e as linhas que cada VM gravou no log durante o caso.
   Embaixo aparece a tela de cada VM ao vivo (a mesma do console do Bark): quando um caso roda, a
   tela da VM que trabalhou se acende e o log dela mostra o pedido chegando.
   As VMs nao falam direto entre si: no caso 08 o worker1 devolve ao PC e o PC repassa ao worker2.
   Se o worker1 e o worker2 estiverem fora do ar, o `PAINEL.bat` sobe o laboratorio antes.

Para desligar o laboratorio, no Ubuntu: `sudo bash ~/maned-lang-docs/laboratorio/lab/parar_lab.sh`.

## Rodar na mao, no Ubuntu

```sh
cd "/mnt/c/caminho/da/pasta/laboratorio"         # a pasta deste repositorio, vista pelo Ubuntu
bash lab/instalar_wsl.sh                       # instala, copia para ~/maned-lang-docs e roda tudo
cd ~/maned-lang-docs/laboratorio
bash casos/rodar_todos.sh                      # roda e confere os 13 casos de novo
bash casos/apresentar.sh 04 07 10              # modo apresentacao, so os casos escolhidos
```

## Memoria

worker1 e worker2 tem 1 GB cada como limite, mas usam uns 70 MB na pratica; o padrao do WSL basta.
O worker XLM-R (System One) precisa de uma VM de 8 GB (o minimo que passa na checagem de memoria):
suba com `XLM=1 RAM_XLM=8192` e aumente a memoria do WSL em `%UserProfile%\.wslconfig`
(`[wsl2]` / `memory=12GB`). Isso pede um PC com 16 GB (apertado) ou 32 GB (folgado).

A documentacao completa, com codigo, saidas e explicacao de cada caso, esta no documento
"Maned na pratica: laboratorio com varias maquinas".
