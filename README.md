# Jev: segurança em espaço confinado (PET) com a Maned

Trabalho da pós sobre a linguagem **Maned** (dataflow só com inteiros, de Fabiano Dicheti).
O repositório tem duas partes, que andam juntas:

| Pasta | O que é |
|---|---|
| [`jev-seguranca-trabalho/`](jev-seguranca-trabalho/README.md) | **O Jev**: o tutorial System One da Maned adaptado para relatos de atividades em espaço confinado. Cada relato recebe o **nível de risco** (baixo, médio, alto) e a **etapa da PET que falhou** (EPI e foto, curso NR-33, medição de gases, vigia, bloqueio de energia, plano de resgate ou nenhuma). Um segundo programa `.mnd` analisa o histórico de atividades e mostra **qual etapa mais evita acidente**. Python + programas `.mnd`, com interface web. |
| [`laboratorio/`](laboratorio/README.md) | **O laboratório**: um controlador e três workers Bark (worker1, worker2 e xlm) em máquinas virtuais QEMU, e 13 casos `.mnd` que mostram a Maned distribuindo cálculo entre máquinas. O worker **xlm** roda o modelo XLM-R que o Jev usa. |

Os relatos e o histórico de atividades são **fictícios**, escritos para este trabalho.

## Como o Jev funciona

1. Chega o relato de uma atividade (texto).
2. A **memória** (`01_lookup.mnd`) procura relatos parecidos que já aprendeu e responde em cerca de 0,2 s quando conhece.
3. Quando não tem confiança, o **XLM-R** (`02_xlm_classify.mnd`, no worker xlm) compara o relato com cada resposta (uma descrição escrita e o protótipo dos exemplos dela) e escolhe a mais parecida.
4. A resposta do XLM-R **ensina a memória** (`03_record.mnd`). Cada resposta sai com um nível: `auto`, `verify` ou `review`.
5. À parte, o `07_analise_etapas.mnd` compara a taxa de acidente com e sem cada etapa da PET.

## Resultado (PC com Ryzen 5 5500, 05/12/2026)

Relatos que a memória nunca viu (o número honesto):

| Pergunta | Acerto do XLM-R | Acerto da resposta |
|---|---|---|
| Nível de risco | 76,1% | 76,1% |
| Etapa que falhou | 88,0% | 88,0% |

As quatro checagens do tutorial passaram nas duas perguntas. Na análise das 2000 atividades fictícias, a
medição de gases é a etapa que mais evita acidente (31,2% de acidentes sem ela, 5,7% com ela) e o plano de
resgate é a que mais evita que o acidente seja grave. Detalhes: [`jev-seguranca-trabalho/README.md`](jev-seguranca-trabalho/README.md).

## Rodar no Windows

Precisa de: Windows 10 ou 11 com WSL2 e Ubuntu 22.04, virtualização ligada na BIOS (SVM ou VT-x),
16 GB de RAM (o worker XLM-R usa 8 GB), uns 5 GB livres e internet na primeira vez.

1. `laboratorio\INSTALAR_E_RODAR.bat`: instala o laboratório e roda os 13 casos.
2. `jev-seguranca-trabalho\JEV_INSTALAR_E_RODAR.bat`: baixa o modelo (1,85 GB), prepara o worker XLM-R,
   avalia os relatos, roda a análise e abre a interface em http://localhost:8808.
3. Das próximas vezes: `jev-seguranca-trabalho\JEV_ABRIR.bat`.
4. Com a máquina do professor servindo o modelo: `JEV_ABRIR.bat IP USUARIO SENHA`, no terminal.
5. Só a análise das etapas, sem worker: `jev-seguranca-trabalho\JEV_ANALISE.bat`.

As senhas dos workers ficam só no Ubuntu (`~/.config/maned/*.env`, permissão 600) e nunca entram no
repositório nem nos programas `.mnd`, que leem tudo com `env()`.

## Créditos

A linguagem Maned, o Bark, o worker XLM-R e o tutorial System One são de Fabiano Dicheti
([maned-lang.com](https://maned-lang.com)). Este repositório traz o laboratório, a adaptação para a PET em
espaço confinado e os scripts para rodar tudo no Windows.
