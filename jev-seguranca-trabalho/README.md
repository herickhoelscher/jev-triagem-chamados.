# Jev: segurança em espaço confinado (PET, NR-33)

Adaptação do tutorial **System One em Python** da Maned (`tutorials/system-one-python`) para um caso de
uso de segurança do trabalho: equipes que entram em espaços confinados (caixas subterrâneas, galerias de
cabos, câmaras transformadoras, tanques, tubo de sucção) precisam de uma **PET** (Permissão de Entrada e
Trabalho) e cumprir uma série de etapas antes e durante a atividade.

O projeto tem duas partes:

1. **Classificar o relato de uma atividade.** Cada relato em texto recebe duas respostas:

   | Pergunta | Respostas |
   |---|---|
   | Nível de risco | `baixo` (PET completa, ou a falha foi corrigida antes de alguém entrar), `medio` (a etapa falhou com a equipe dentro, sem ferido), `alto` (a etapa falhou com gente dentro e houve exposição: mal-estar, lesão, choque, queda) |
   | Etapa da PET que falhou | `epi` (EPI e a foto dele no aplicativo), `nr33` (curso NR-33), `gases` (medição de gases), `vigia`, `bloqueio` (bloqueio de energia), `resgate` (plano de resgate), `nenhuma` |

2. **Descobrir qual etapa mais evita acidente.** O `07_analise_etapas.mnd` lê um histórico de atividades
   (cada etapa cumprida ou não, se houve acidente e se foi grave) e compara a taxa de acidente com e sem
   cada etapa. O resultado é o ranking das etapas, a gravidade e uma tabela de risco pelo número de etapas
   que falharam.

**Todos os dados são fictícios**, escritos para este trabalho (`ferramentas/gera_corpus.py` e
`ferramentas/gera_atividades.py`). Não são dados de nenhuma empresa.

**Limite:** o Jev lê texto. A foto do trabalhador com o EPI não é analisada; ela entra como item do
checklist (foto enviada ou não), dentro da etapa `epi`.

## Como funciona

**Parte 1, o relato** (a mesma estrutura do tutorial, rodando duas vezes, uma por pergunta):

1. Chega um relato (texto).
2. A **memória** (`01_lookup.mnd`) procura relatos parecidos que já aprendeu. Se conhece, responde em
   milissegundos, sem chamar ninguém.
3. Se não conhece, o relato vai para o **worker XLM-R** (`02_xlm_classify.mnd`), um modelo de linguagem
   rodando em outra máquina. Ele transforma o relato em um vetor e escolhe a resposta mais próxima.
   Cada resposta é representada por uma descrição escrita e por um **protótipo**: a média dos vetores dos
   relatos de treino daquela resposta (`02_label_prototype.mnd`).
4. Quando o XLM-R tem confiança, a memória **aprende** a resposta (`03_record.mnd`). Na próxima vez, ela
   mesma responde.

As duas perguntas usam a mesma memória: cada resposta é uma coluna dela, e cada pergunta só olha as
colunas das suas respostas.

**Parte 2, a análise** (`07_analise_etapas.mnd`, sem worker): somas de máscaras 0/1 com `matmul` sobre
`dados/atividades.csv`, como o `05_eval.mnd` faz com as linhas da avaliação.

Todo o cálculo está nos programas `.mnd`. O Python (`consumers/python/decide.py` e `test_ui.py`) e os `.sh`
só leem e escrevem arquivos e ligam os processos, como no tutorial original.

## Resultado no PC (05/12/2026)

Ryzen 5 5500 com KVM, worker XLM-R com 8 GB e 4 núcleos. A avaliação (`05_eval.sh`) começa com a memória
vazia e passa 336 relatos pelas duas perguntas: 672 pedidos em 585 s. As quatro checagens do tutorial
passaram nas duas perguntas (1 1 1 1).

**Nível de risco**

| Passada | Relatos | Acerto do XLM-R | Acerto da resposta | Reconhecidos pela memória | Tempo médio |
|---|---|---|---|---|---|
| 1ª, memória vazia | 126 | 87,3% | 88,0% | 0 | 569 ms |
| 2ª, os mesmos | 126 | 87,3% | 88,0% | 112 | 197 ms |
| Variações | 42 | 83,3% | 88,0% | 35 | 180 ms |
| Inéditos | 42 | 76,1% | 76,1% | 0 | 429 ms |

**Etapa da PET que falhou**

| Passada | Relatos | Acerto do XLM-R | Acerto da resposta | Reconhecidos pela memória | Tempo médio |
|---|---|---|---|---|---|
| 1ª, memória vazia | 126 | 92,8% | 92,8% | 0 | 546 ms |
| 2ª, os mesmos | 126 | 92,8% | 92,8% | 125 | 172 ms |
| Variações | 42 | 92,8% | 95,2% | 42 | 311 ms |
| Inéditos | 42 | 88,0% | 88,0% | 0 | 563 ms |

Como ler: a passada de **inéditos** é o número honesto, porque os protótipos são feitos com os relatos de
treino (por isso o XLM-R acerta mais na 1ª e na 2ª passada). Nos inéditos, a memória respondeu sozinha 10
relatos na pergunta de risco e 9 na de etapa, e acertou todos. O que a memória aprendeu está em
`resultados/memory.tsv`; os 7 relatos que o verificador segurou para revisão, em `resultados/review.tsv`.

**Por que o protótipo.** Só com descrições escritas (o jeito do tutorial), o XLM-R acertou 64,3% do risco e
61,9% da etapa nos inéditos, mesmo com as descrições escolhidas pelo acerto entre 100 candidatas
(`resultados/vetores/escolha.txt`). Com o protótipo de cada resposta (a média dos relatos de treino dela),
76,1% e 88,0%. O risco é mais difícil porque depende de um detalhe do relato (corrigiram antes de entrar?
alguém passou mal?), e não do assunto, que é o que o vetor do XLM-R captura melhor.

**Análise das etapas** (`resultados/analise.txt`, sobre as 2000 atividades fictícias):

| Etapa | Acidentes sem a etapa | Com a etapa | Vezes mais | Graves, dos acidentes sem / com |
|---|---|---|---|---|
| medição de gases | 31,2% | 5,7% | 5,5x | 28,5% / 28,2% |
| bloqueio de energia | 28,1% | 6,6% | 4,3x | 38,6% / 21,7% |
| EPI e foto | 21,3% | 7,8% | 2,7x | 38,4% / 24,6% |
| vigia | 21,0% | 7,5% | 2,8x | 40,3% / 22,6% |
| curso NR-33 | 17,5% | 8,4% | 2,1x | 33,3% / 27,1% |
| plano de resgate | 14,4% | 8,4% | 1,7x | 55,1% / 19,1% |

A medição de gases é a etapa que mais evita acidente; o plano de resgate quase não muda a chance de
acidente, mas é a que mais evita que ele seja grave. Atividades com todas as etapas cumpridas: 0,8% de
acidentes; com alguma falha: 16,8%. Pela tabela de risco, 0 etapas faltando dá 0,8%, 1 dá 9,7%, 2 dá 26,3%
e 3 ou mais dá 35,4%. Como os dados são gerados com efeitos plantados (`ferramentas/gera_atividades.py`),
o resultado mostra que o programa encontra o que estava lá; com dados reais, a mesma conta responde a
pergunta de verdade. É uma comparação simples, não prova causa: etapas que falham juntas se misturam, e
por isso a coluna "só ela falhou" da interface separa as atividades em que uma etapa falhou sozinha.

## Mapa dos arquivos

**Preparação (uma vez)**

| Arquivo | O que faz |
|---|---|
| `00_download.sh` | baixa o tokenizer, as estatísticas de normalização e o modelo XLM-R em inteiros (1,85 GB) |
| `00_provision.mnd` | grava o modelo no disco do worker XLM-R |
| `00_embed_check.mnd` | teste: uma frase vai ao worker e volta como um vetor de 1024 números |
| `00_init_memory.mnd` | cria a memória vazia (`work/memory.dqt`: contagens de 4096 recursos x 32 respostas) |

**O ciclo de um relato**

| Arquivo | O que faz |
|---|---|
| `01_lookup.mnd` | a via rápida: quebra o relato em recursos e decide pela memória se ele é conhecido, qual resposta e com que confiança |
| `02_label_embed.mnd` | transforma cada descrição (ou cada relato de exemplo) em vetor, uma vez só |
| `02_label_prototype.mnd` | o protótipo de uma resposta: a média dos vetores dos relatos de treino dela, normalizada |
| `02_xlm_classify.mnd` | a via lenta: manda o relato ao worker e escolhe a linha mais parecida (cosseno) |
| `03_record.mnd` | ensina a memória: soma os recursos do relato na coluna da resposta certa |
| `04_query.sh` | o ciclo completo em shell: memória, XLM-R quando precisa, aprender, ou mandar para revisão |
| `01_lookup.sh`, `02_xlm_classify.sh`, `03_record.sh` | rodam cada etapa sozinha, para testar |
| `06_rebuild.sh` | refaz a memória a partir de `work/memory.tsv` |
| `_common.sh` | funções compartilhadas pelos `.sh` |
| `policy.csv` | os limites de cada nível de exigência (baixa, média, alta): auto, verify, disputa e ajuste da confiança |

**Análise das etapas**

| Arquivo | O que faz |
|---|---|
| `07_analise_etapas.mnd` | taxa de acidente com e sem cada etapa, posição de cada uma, gravidade, "só ela falhou" e a tabela de risco |
| `dados/atividades.csv` | 2000 atividades fictícias: as 6 etapas (1 cumprida, 0 falhou), `acidente` e `grave` |

**Uso e avaliação**

| Arquivo | O que faz |
|---|---|
| `consumers/python/decide.py` | o mesmo ciclo do `04_query.sh`, em Python com o `manedpy`; `--pet "relato"` faz as duas perguntas |
| `test_ui.py` | a interface web (http://localhost:8808): classificar relato, análise das etapas e API |
| `05_eval.sh` e `05_eval.mnd` | a avaliação: 336 relatos x 2 perguntas em quatro passadas, as métricas e as 4 checagens por pergunta |
| `corpus/labels.tsv` | as respostas: a melhor descrição escrita de cada uma e a linha `@exemplos` (o protótipo) |
| `corpus/messages.tsv`, `variants.tsv`, `unseen.tsv` | os relatos: treino (126), variações (42) e inéditos (42); colunas idioma, risco, etapa, texto |
| `corpus/candidatas.tsv` | 10 descrições candidatas por resposta, de onde saiu a de `labels.tsv` |
| `ferramentas/gera_corpus.py` | escreve os três arquivos de relatos (os textos estão nele) |
| `ferramentas/gera_atividades.py` | gera `dados/atividades.csv` (semente fixa, efeitos plantados de propósito) |
| `ferramentas/escolhe_descricoes.py` | mede o acerto das descrições e do protótipo nos vetores de `resultados/vetores` (precisa de numpy) |
| `ferramentas/simula_memoria.py` | refaz a memória em Python sem o worker, para conferir o corpus antes da avaliação (precisa de sentencepiece) |

**Windows (WSL2)**

| Arquivo | O que faz |
|---|---|
| `jev_wsl.sh` | todas as fases no Ubuntu: pacotes, preparar, worker, disco, provisionar, vetores, avaliar, analisar, interface, professor |
| `JEV_INSTALAR_E_RODAR.bat`, `JEV_ABRIR.bat`, `JEV_ANALISE.bat`, `JEV_VETORES.bat`, `JEV_DIAGNOSTICO.bat` | atalhos de um clique para as fases (abaixo) |
| `tecla_na_vm.py`, `monitor_da_vm.py` | apertam teclas e mandam comandos para a VM do worker pelo monitor do QEMU |
| `resultados/` | o que volta do Ubuntu: instalação, avaliação, análise, decisões, memória, vetores, telas e diagnóstico |

O que roda fica fora desta pasta, no Ubuntu: a cópia do projeto em `~/jev-seguranca-trabalho` (com a
memória em `work/`), o Python em `~/jev-venv` e o login do worker em `~/.config/maned/xlm.env`, que nunca
vai para o git. O worker XLM-R é uma VM do laboratório (`../laboratorio`), por isso as duas pastas andam juntas.

## Rodar no PC (Windows)

Pré-requisito: o laboratório já instalado (`laboratorio\INSTALAR_E_RODAR.bat`), porque o worker XLM-R
roda numa das máquinas virtuais dele.

- **`JEV_INSTALAR_E_RODAR.bat`**: instala o Python e a `manedpy`, baixa o modelo (1,85 GB, só na primeira
  vez; quem já rodou a versão de chamados de TI reaproveita o que baixou), sobe o worker XLM-R com 8 GB e
  4 núcleos, manda o modelo para ele, roda a avaliação e a análise e abre a interface em http://localhost:8808.
- **`JEV_ABRIR.bat`**: só abre a interface, com o worker do laboratório.
- **`JEV_ABRIR.bat IP USUARIO SENHA`**: abre a interface usando a máquina do professor como worker, no dia da aula.
- **`JEV_ANALISE.bat`**: roda só a análise das etapas e mostra o resultado (não precisa do worker).
- **`JEV_VETORES.bat`**: mede os vetores do XLM-R dos relatos e das descrições candidatas (`resultados\vetores`).
- **`JEV_DIAGNOSTICO.bat`**: salva a tela, o log e o estado do worker XLM-R em `resultados\diagnostico`.

## Rodar na mão, no Ubuntu

```sh
set -a; . ~/.config/maned/xlm.env; set +a     # endereço e login do worker
export MANEDPY_LIB=~/.local/lib/maned-capi-0.4.3-x86_64-unknown-linux-gnu/lib/libmaned_c.so
cd ~/jev-seguranca-trabalho
~/jev-venv/bin/python consumers/python/decide.py --pet "O vigia saiu do posto e o técnico passou mal na galeria."
~/jev-venv/bin/python consumers/python/decide.py "Sem medição de gases, o técnico desceu e passou mal." gases vigia bloqueio
maned-run 07_analise_etapas.mnd                    # a análise das etapas
sh ./05_eval.sh                                    # a avaliação completa (~15 min)
```

## O que mudou em relação ao tutorial

| Arquivo | Mudança |
|---|---|
| `corpus/*` | relatos fictícios de PET com duas respostas cada, em vez de mensagens com uma |
| `02_label_prototype.mnd` (novo) e `_common.sh`, `decide.py` | a descrição `@exemplos`: o protótipo da resposta, média dos relatos de treino |
| `01_lookup.mnd` | o limite de "conhecido" passou de 70% para 85%: relatos da PET repetem muitas palavras |
| `04_query.sh`, `decide.py` | o limite para aprender sem modo treino (`S1_LEARN`) passou de 70‰ para 20‰, medido nos inéditos |
| `05_eval.sh` | as duas perguntas sobre cada relato, uma avaliação (`05_eval.mnd`) por pergunta |
| `07_analise_etapas.mnd` (novo) | a análise das etapas da PET |
| `test_ui.py` | interface em português: as duas perguntas, exemplos, aba de análise |
| `jev_wsl.sh`, `JEV_*.bat` | instalação e execução no Ubuntu (WSL2) do Windows |

## Dois problemas do worker XLM-R no WSL2, e as soluções

1. **"the disk has no GPT"** no `tensor::provision`: o disco virtual do worker estava em branco. A fase
   `disco` instala o Bark nele pela tela do worker (tecla `I`, opção 1, palavra `replace`), uma vez só.
2. **"disk write failed"** na gravação do modelo, com `command 0x25 timed out` no log serial: o Bark mediu
   o processador a 114 MHz em vez de 3588 MHz, porque o KVM reentregava de uma vez os ticks atrasados do
   PIT. O `subir_lab.sh` usa `-global kvm-pit.lost_tick_policy=discard`, e a medida saiu certa.
