#!/usr/bin/env bash
# Jev (System One) para a PET em espaco confinado (NR-33), no Ubuntu (WSL2), em fases.
#
# O JEV_INSTALAR_E_RODAR.bat chama as fases nesta ordem. As de root rodam com "wsl -u root",
# que nao pede senha; as outras rodam com o seu usuario do Ubuntu.
#   pacotes      (root)     python3-venv, pip e perl pelo apt
#   worker       (root)     sobe o laboratorio com o worker XLM-R em 8 GB e 4 nucleos (lab ja instalado)
#   disco        (root)     uma vez so: instala o Bark no disco do worker XLM-R pela tela dele (tecla I)
#   preparar     (usuario)  manedpy em ~/jev-venv, libmaned_c 0.4.3, copia do projeto para ~/jev-seguranca-trabalho,
#                           ~/.config/maned/xlm.env, tokenizer, estatisticas e o modelo de 1,85 GB
#   provisionar  (usuario)  manda o modelo para o disco do worker e espera ele ficar pronto
#   avaliar      (usuario)  memoria vazia, 336 relatos x 2 perguntas em quatro passadas (05_eval.sh), a analise e os exemplos
#   analisar     (usuario)  so a analise das etapas (07_analise_etapas.mnd), sem worker
#   vetores      (usuario)  os vetores do XLM-R dos relatos e das descricoes candidatas (resultados/vetores)
#   interface    (usuario)  a interface web em http://localhost:8808
#   professor IP USUARIO SENHA  (usuario)  passa a usar a maquina do professor como worker
# Os resultados voltam para jev-seguranca-trabalho\resultados, na pasta do Windows.
set -euo pipefail
FASE=${1:-}
ORIGEM=$(cd "$(dirname "$0")" && pwd)                 # a pasta jev-seguranca-trabalho do Windows (via /mnt/c)
VOLTA=$ORIGEM/resultados
mkdir -p "$VOLTA"
if [ "$(id -u)" = 0 ]; then
  CASA=$(cat "$VOLTA/.casa_wsl" 2>/dev/null || true)
  [ -n "$CASA" ] || CASA=$(getent passwd 1000 | cut -d: -f6)
else
  CASA=$HOME
  echo "$HOME" > "$VOLTA/.casa_wsl"
fi
PROJ=$CASA/jev-seguranca-trabalho
ANTIGO=$CASA/jev-chamados-ti                          # a versao anterior (chamados de TI), se existir
LAB=$CASA/maned-lang-docs/laboratorio
VENV=$CASA/jev-venv
CAPI=$CASA/.local/lib/maned-capi-0.4.3-x86_64-unknown-linux-gnu
REL=https://github.com/FabianoDicheti/maned/releases/download/v0.4.3
export PATH="$CASA/.local/bin:$PATH"
export MANEDPY_LIB="$CAPI/lib/libmaned_c.so"
export LC_ALL=C.UTF-8
# manedpy 0.4.2 com a libmaned_c 0.4.3 das ferramentas: o ABI e o mesmo, so avisa a diferenca de versao
export PYTHONWARNINGS="ignore:manedpy was built against:RuntimeWarning"
chmod -f a+rwX "$VOLTA" 2>/dev/null || true
log() { tee -a "$VOLTA/$1"; }

carrega_env() {   # o endereco e o login do worker, que os .mnd leem com env()
  set -a; . "$HOME/.config/maned/xlm.env"; set +a
}

espera_worker() {  # espera o worker responder; com "pronto", espera ready=1
  local quer=${1:-http} max=${2:-300}
  for _ in $(seq 1 "$max"); do
    st=$(curl -s --max-time 3 "http://$S1_WORKER_HOST:4780/api/status" || true)
    if [ -n "$st" ]; then
      [ "$quer" = http ] && return 0
      echo "$st" | python3 -c 'import sys,json; sys.exit(0 if json.load(sys.stdin).get("ready") else 1)' && return 0
    fi
    sleep 2
  done
  return 1
}

status_worker() {
  curl -s --max-time 5 "http://$S1_WORKER_HOST:4780/api/status" | python3 -c '
import sys, json
s = json.load(sys.stdin)
print("worker", s.get("alias"), "| ready:", s.get("ready"), "|", s.get("status_line"))
for r in s.get("requirements", []):
    print(" -", r["check"].ljust(8), "ok   " if r["ok"] else "FALHA", "|", r["detail"])'
}

case "$FASE" in
pacotes)
  echo "== [1/7] Pacotes do Ubuntu (python3-venv, pip, perl)" | log instalacao.txt
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv python3-pip perl curl rsync >/dev/null
  echo "ok" | log instalacao.txt
  ;;

worker)
  echo "== [4/7] Worker XLM-R (8 GB, 4 nucleos) no laboratorio" | log instalacao.txt
  [ -f "$LAB/lab/subir_lab.sh" ] || { echo "Laboratorio nao encontrado em $LAB: rode antes o laboratorio\\INSTALAR_E_RODAR.bat" | log instalacao.txt; exit 1; }
  # traz a versao atual dos scripts do laboratorio (subir_lab.sh com SMP_XLM) da pasta do Windows
  rsync -a --exclude 'imgs/' --exclude 'estado/' "$ORIGEM/../laboratorio/lab/" "$LAB/lab/"
  find "$LAB/lab" -name '*.sh' -exec sed -i 's/\r$//' {} +
  # disco do xlm ainda sem o Bark instalado: garante 8 GB (sistema + particao BARK DATA com o modelo)
  DISCO=$LAB/lab/estado/xlm-disk.qcow2
  if [ -f "$DISCO" ] && [ ! -f "$LAB/lab/estado/xlm-disk.instalado" ]; then
    bash "$LAB/lab/parar_lab.sh" >/dev/null 2>&1 || true
    qemu-img resize -q "$DISCO" 8G 2>/dev/null || true
  fi
  cd "$LAB"
  BARK_ENV="$CASA/.config/maned/bark.env" XLM=1 RAM_XLM=8192 SMP_XLM=4 TELA="${TELA:-0}" bash lab/subir_lab.sh 2>&1 | log instalacao.txt
  # a velocidade que o Bark do xlm mediu (com KVM deve ficar perto da do processador, na casa dos GHz)
  for _ in $(seq 1 60); do grep -q 'TSC ~' lab/estado/xlm-serial.log 2>/dev/null && break; sleep 1; done
  tr -d '\r' < lab/estado/xlm-serial.log | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' | grep -m1 'TSC ~' | sed 's/^/xlm: /' | log instalacao.txt || true
  ;;

disco)
  # Uma vez so: instala o Bark no disco do worker xlm pela tela dele ([I], opcao 1, palavra "replace"),
  # como a documentacao manda fazer no teclado da maquina. Sem isso o disco nao tem GPT e o
  # tensor::provision recusa criar a particao BARK DATA onde o modelo fica guardado.
  ESTADO=$LAB/lab/estado; MON=/tmp/xlm.mon; TELAS=$VOLTA/telas
  if [ -f "$ESTADO/xlm-disk.instalado" ]; then
    echo "== [5/7] Bark ja instalado no disco do worker XLM-R" | log instalacao.txt; exit 0
  fi
  echo "== [5/7] Instalando o Bark no disco do worker XLM-R (uma vez so)" | log instalacao.txt
  [ -S "$MON" ] || { echo "o worker xlm nao esta no ar: rode a fase worker" | log instalacao.txt; exit 1; }
  mkdir -p "$TELAS"
  for _ in $(seq 1 150); do curl -s --max-time 2 http://10.0.0.23:4780/health >/dev/null && break; sleep 2; done
  sleep 5
  foto() { python3 "$LAB/lab/foto_da_tela.py" "$MON" "$TELAS/$1.png" >/dev/null 2>&1 || true; }
  tecla() { python3 "$ORIGEM/tecla_na_vm.py" "$MON" "$@"; }
  antes=$(wc -l < "$ESTADO/xlm-serial.log")
  foto xlm_0_status
  tecla i; sleep 4; foto xlm_1_pagina_instalar
  tecla 1; sleep 3; foto xlm_2_confirmar
  tecla r e p l a c e ret; sleep 20; foto xlm_3_instalado
  tecla x; sleep 3; foto xlm_4_status
  novas=$(tail -n +"$((antes + 1))" "$ESTADO/xlm-serial.log" | tr -d '\r' | sed 's/\x1b\[[0-9;]*[A-Za-z]//g')
  echo "$novas" | grep -i -E 'install|gpt|lba|part|ident' | tail -20 | log instalacao.txt || true
  # repetir esta fase num disco ja instalado nao muda nada: la a opcao 1 pede a palavra "update", nao "replace"
  if echo "$novas" | grep -qi 'install'; then touch "$ESTADO/xlm-disk.instalado"; fi
  ;;

vetores)
  # Os vetores do XLM-R (brancos, unitarios, 256 numeros) de todos os relatos do corpus e das descricoes
  # candidatas, para escolher as descricoes das respostas medindo o acerto (resultados/vetores).
  cd "$PROJ"; carrega_env
  cp "$ORIGEM"/corpus/*.tsv corpus/
  D=$VOLTA/vetores; mkdir -p "$D"
  for f in messages variants unseen; do awk -F'\t' -v f=$f 'NF>=4{print f"\t"$2"\t"$3"\t"$4}' corpus/$f.tsv; done > "$D/textos.tsv"
  cp corpus/candidatas.tsv "$D/candidatas.tsv"
  lote() {  # lote ARQUIVO_DE_LINHAS SAIDA_CSV : 20 linhas por chamada do 02_label_embed.mnd
    : > "$2"; rm -f work/q/lote_*
    split -l 20 -d -a 3 "$1" work/q/lote_
    for l in work/q/lote_*; do
      cp "$l" work/q/new_descs.txt
      maned-run 02_label_embed.mnd > work/vetores.log 2>&1 || { cat work/vetores.log | log instalacao.txt; exit 1; }
      cat work/q/new_u.csv >> "$2"
    done
  }
  t0=$(date +%s)
  cut -f4 "$D/textos.tsv" > work/q/textos.txt;       lote work/q/textos.txt "$D/textos_u.csv"
  cut -f2 "$D/candidatas.tsv" > work/q/cands.txt;     lote work/q/cands.txt "$D/candidatas_u.csv"
  echo "vetores: $(grep -c . "$D/textos_u.csv") relatos e $(grep -c . "$D/candidatas_u.csv") descricoes em $(( $(date +%s) - t0 )) s" | log instalacao.txt
  "$VENV/bin/python" ferramentas/escolhe_descricoes.py "$D" "$D/labels_escolhidas.tsv" > "$D/escolha.txt" 2>&1 || true
  ;;

diagnostico)
  # Retrato do worker xlm para entender uma falha: tela, pagina de log, disco no QEMU e o log serial.
  set +e +o pipefail
  ESTADO=$LAB/lab/estado; MON=/tmp/xlm.mon; D=$VOLTA/diagnostico; mkdir -p "$D"
  foto() { python3 "$LAB/lab/foto_da_tela.py" "$MON" "$D/$1.png" >/dev/null 2>&1 || true; }
  {
    echo "== diagnostico $(date '+%d/%m %H:%M:%S')"
    echo "-- memoria do Ubuntu (WSL)"; free -m; nproc
    echo "-- dmesg"; dmesg 2>/dev/null | grep -i -E 'oom|killed|out of memory|hung|blocked' | tail -10
    ps -eo args | grep '[q]emu-system.*-name xlm' | tr ' ' '\n' | grep -E '^(-m|-smp|file=|-drive|-device)$|qcow2|ahci|cache' | paste -sd' '
    python3 "$ORIGEM/monitor_da_vm.py" "$MON" "info block" || true
    qemu-img info "$ESTADO/xlm-disk.qcow2" 2>&1 | head -6 || true
    curl -s --max-time 5 http://10.0.0.23:4780/api/status | python3 -m json.tool 2>&1 | head -80
  } > "$D/worker.txt" 2>&1
  foto xlm_tela
  python3 "$ORIGEM/tecla_na_vm.py" "$MON" l; sleep 2; foto xlm_log
  python3 "$ORIGEM/tecla_na_vm.py" "$MON" l
  tr -d '\r' < "$ESTADO/xlm-serial.log" | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' | tail -n 200 > "$D/xlm_serial.txt"
  chmod -R a+rwX "$D" 2>/dev/null || true
  echo "diagnostico salvo em jev-seguranca-trabalho\\resultados\\diagnostico" | log instalacao.txt
  ;;

preparar)
  echo "== [2/7] Python, manedpy e o projeto" | log instalacao.txt
  [ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip >/dev/null
  "$VENV/bin/pip" install -q "manedpy==0.4.2" 2>&1 | log instalacao.txt
  if [ ! -f "$MANEDPY_LIB" ]; then
    tmp=$(mktemp -d)
    pacote=maned-capi-0.4.3-x86_64-unknown-linux-gnu.tar.gz
    curl -fsSL -o "$tmp/$pacote" "$REL/$pacote"
    curl -fsSL -o "$tmp/SHA256SUMS" "$REL/SHA256SUMS"
    (cd "$tmp" && sha256sum -c SHA256SUMS --ignore-missing) | log instalacao.txt
    mkdir -p "$CASA/.local/lib"
    tar -xzf "$tmp/$pacote" -C "$CASA/.local/lib"
    rm -rf "$tmp"
  fi
  echo "manedpy $("$VENV/bin/pip" show manedpy | sed -n 's/^Version: //p') com libmaned_c 0.4.3" | log instalacao.txt
  # quem ja rodou a versao de chamados de TI: aproveita o modelo baixado (1,85 GB) em vez de baixar de novo
  if [ ! -d "$PROJ" ] && [ -d "$ANTIGO/work" ]; then
    mkdir -p "$PROJ/work"
    for f in sentencepiece.bpe.model xlm-stats.dqt; do [ -f "$ANTIGO/work/$f" ] && cp "$ANTIGO/work/$f" "$PROJ/work/"; done
    find "$ANTIGO/work" -maxdepth 1 -name '*.dqt' ! -name 'memory.dqt' ! -name 'xlm-stats.dqt' -exec mv {} "$PROJ/work/" \; 2>/dev/null || true
    echo "modelo reaproveitado de $ANTIGO" | log instalacao.txt
  fi
  mkdir -p "$PROJ"
  rsync -a --exclude 'work/' --exclude 'resultados/' "$ORIGEM/" "$PROJ/"
  find "$PROJ" -name '*.sh' -exec sed -i 's/\r$//' {} +
  chmod +x "$PROJ"/*.sh
  if [ ! -f "$HOME/.config/maned/xlm.env" ]; then
    mkdir -p "$HOME/.config/maned"
    ( umask 077
      { echo "# Worker XLM-R do Jev. No laboratorio e a VM xlm, com a identidade de fabrica da imagem."
        echo "# Na aula, rode JEV_ABRIR.bat IP USUARIO SENHA para usar a maquina do professor."
        echo "XLM_USER=worker"
        echo "XLM_PASS=12345"
        echo "S1_WORKER_HOST=10.0.0.23"
      } > "$HOME/.config/maned/xlm.env" )
    echo "criado ~/.config/maned/xlm.env (permissao 600)" | log instalacao.txt
  fi
  echo "== [3/7] Tokenizer, estatisticas e o modelo (1,85 GB, so na primeira vez)" | log instalacao.txt
  cd "$PROJ"
  WITH_WEIGHTS=1 sh ./00_download.sh 2>&1 | log instalacao.txt
  mkdir -p "$VOLTA/.cache"
  cp -f work/sentencepiece.bpe.model work/xlm-stats.dqt "$VOLTA/.cache/" 2>/dev/null || true
  ;;

provisionar)
  echo "== [6/7] Modelo no worker" | log instalacao.txt
  cd "$PROJ"; carrega_env
  espera_worker http 300 || { echo "o worker $S1_WORKER_HOST nao respondeu" | log instalacao.txt; exit 1; }
  status_worker 2>&1 | log instalacao.txt
  pesos=$(curl -s --max-time 5 "http://$S1_WORKER_HOST:4780/api/status" | python3 -c 'import sys,json; print(json.load(sys.stdin).get("weights",""))' || true)
  case "$pesos" in "no model"*|REFUSED*) espera=0 ;; *) espera=60 ;; esac
  if [ "$espera" -gt 0 ] && espera_worker pronto "$espera"; then   # um modelo ja provisionado leva um tempo para carregar do disco
    echo "o worker ja esta pronto, com o modelo carregado" | log instalacao.txt
  else
    echo "enviando o modelo (1,85 GB) para o disco do worker, $(date +%H:%M:%S)" | log instalacao.txt
    if ! maned-run 00_provision.mnd 2>&1 | log instalacao.txt; then
      echo "--- diagnostico $(date +%H:%M:%S): espaco no Ubuntu e o fim do log serial do worker" | log instalacao.txt
      df -h "$CASA" 2>&1 | log instalacao.txt
      tail -n 400 "$LAB/lab/estado/xlm-serial.log" 2>/dev/null | tr -d '\r' | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' \
        | grep -i -E 'ahci|disk|write|provision|data|error|fail|timeout' | tail -25 | log instalacao.txt || true
      exit 1
    fi
    echo "esperando o worker carregar o modelo..." | log instalacao.txt
    espera_worker pronto 600 || { status_worker 2>&1 | log instalacao.txt; echo "o worker nao ficou pronto" | log instalacao.txt; exit 1; }
  fi
  status_worker 2>&1 | log instalacao.txt
  mkdir -p work/q
  printf '%s\n' "Sem medição de gases, o técnico desceu na câmara subterrânea e passou mal." > work/q/text.txt
  t0=$(date +%s%N)
  maned-run 00_embed_check.mnd > work/embed_check.log 2>&1 || { cat work/embed_check.log | log instalacao.txt; exit 1; }
  echo "primeiro relato virou um vetor de $(head -1 work/q/vector.csv | tr ',' '\n' | wc -l) numeros em $(( ($(date +%s%N) - t0) / 1000000 )) ms" | log instalacao.txt
  ;;

avaliar)
  echo "== [7/7] Avaliacao: 336 relatos x 2 perguntas em quatro passadas (memoria vazia no inicio)" | log instalacao.txt
  cd "$PROJ"; carrega_env
  rsync -a --exclude 'work/' --exclude 'resultados/' "$ORIGEM/" "$PROJ/"; find "$PROJ" -name '*.sh' -exec sed -i 's/\r$//' {} +
  : > "$VOLTA/avaliacao.txt"
  sh ./05_eval.sh 2>&1 | tee -a "$VOLTA/avaliacao.txt" | grep -E '^== |requests in|^checks' | log instalacao.txt || true
  cp -f work/eval/rows_risco.csv work/eval/rows_etapa.csv "$VOLTA/" 2>/dev/null || true
  echo "== Analise das etapas (07_analise_etapas.mnd)" | log instalacao.txt
  maned-run 07_analise_etapas.mnd 2>&1 | grep -v '^note' > "$VOLTA/analise.txt"; grep -E '^(pos|pos_grave|seguras_taxa|inseguras_taxa) ' "$VOLTA/analise.txt" | log instalacao.txt
  for f in memory.tsv pending.tsv review.tsv decisions.tsv; do cp -f "work/$f" "$VOLTA/$f" 2>/dev/null || true; done
  echo "== Exemplos (decide.py)" | log instalacao.txt
  "$VENV/bin/python" consumers/python/decide.py 2>&1 | log exemplos.txt | log instalacao.txt
  ;;

analisar)
  cd "$PROJ"
  rsync -a --exclude 'work/' --exclude 'resultados/' "$ORIGEM/" "$PROJ/"
  maned-run 07_analise_etapas.mnd 2>&1 | grep -v '^note' | tee "$VOLTA/analise.txt"
  ;;

interface)
  cd "$PROJ"; carrega_env
  rsync -a --exclude 'work/' --exclude 'resultados/' "$ORIGEM/" "$PROJ/"; find "$PROJ" -name '*.sh' -exec sed -i 's/\r$//' {} +
  pkill -f "python test_ui.py" 2>/dev/null || true     # um Jev aberto antes (outra janela) prenderia a porta 8808
  echo "Jev no ar em http://localhost:8808 (deixe esta janela aberta; feche para desligar)"
  S1_UI_BIND=0.0.0.0 S1_UI_PORT=8808 exec "$VENV/bin/python" test_ui.py
  ;;

professor)
  [ $# -eq 4 ] || { echo "uso: jev_wsl.sh professor IP USUARIO SENHA"; exit 1; }
  ( umask 077
    { echo "# Worker XLM-R da maquina do professor (configurado pelo JEV_ABRIR.bat)."
      echo "XLM_USER=$3"
      echo "XLM_PASS=$4"
      echo "S1_WORKER_HOST=$2"
    } > "$HOME/.config/maned/xlm.env" )
  echo "worker agora e $2 (para voltar ao laboratorio: JEV_ABRIR.bat sem argumentos)"
  ;;

laboratorio)
  # casos e scripts do laboratorio da pasta do Windows para o Ubuntu (e as senhas com os nomes worker1 e worker2)
  bash "$ORIGEM/../laboratorio/lab/sincroniza.sh" || true
  ( umask 077
    { echo "# Worker XLM-R do Jev. No laboratorio e a VM xlm, com a identidade de fabrica da imagem."
      echo "XLM_USER=worker"
      echo "XLM_PASS=12345"
      echo "S1_WORKER_HOST=10.0.0.23"
    } > "$HOME/.config/maned/xlm.env" )
  ;;

*)
  echo "fase desconhecida: '$FASE'"; exit 1 ;;
esac
