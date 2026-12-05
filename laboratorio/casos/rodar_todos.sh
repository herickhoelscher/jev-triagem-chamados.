#!/usr/bin/env bash
# Roda os 13 casos em sequencia, grava cada saida em ../saidas/ e confere o resultado esperado.
# Pre-requisito: o laboratorio no ar (../lab/subir_lab.sh) e as senhas em ~/.config/maned/bark.env.
#   ./rodar_todos.sh
set -uo pipefail
cd "$(dirname "$0")"
. "${BARK_ENV:-$HOME/.config/maned/bark.env}"
SAIDAS=../saidas; mkdir -p "$SAIDAS"
falhas=0

caso() {  # arquivo, texto esperado na saida, argumentos do maned-run
  local f=$1 esperado=$2; shift 2
  local out="$SAIDAS/${f%.mnd}.txt" t0 t1
  t0=$(date +%s%N)
  { echo "\$ maned-run $f $*"; maned-run "$f" "$@" 2>&1; } > "$out"
  t1=$(date +%s%N)
  echo "[tempo de parede: $(( (t1 - t0) / 1000000 )) ms]" >> "$out"
  if grep -qF -- "$esperado" "$out"; then echo "ok    $f"; else echo "FALHA $f (esperava: $esperado)"; falhas=1; fi
}

caso 01_ola_maned.mnd              "escala_depois_soma : scalar = 14"
caso 02_camada_neural.mnd          "resultado : [2x2] = [6, 8, 10, 0]"
caso 03_bark_vm_local.mnd          "verify: PASS" --verify
caso 04_offload_worker1.mnd            "verify: PASS" --verify
caso 05_pipeline_worker1.mnd           "resultado : [2x2] = [19, 0, 22, 50]" --verify
caso 06_remoto_para_local.mnd      "total : [1] = [134]" --verify
caso 07_dois_workers_paralelo.mnd  "verify: PASS" --verify
caso 08_pipeline_entre_workers.mnd "resultado : [2x2] = [19, 22, 0, 50]" --verify
caso 09_markov_worker2.mnd             "estado_5 : [1x3] = [110, 100, 110]" --verify
caso 10_ml_sweep_dois_workers.mnd  "verify: PASS" --verify
caso 11_fila_async_worker1.mnd         "verify: PASS" --verify

# Caso 12: a mesma camada neural como API HTTP, calculada no worker2.
out="$SAIDAS/12_api_camada_worker2.txt"
maned-serve 12_api_camada_worker2.mnd --port 8080 > /dev/null 2>&1 & srv=$!
sleep 2
printf '1,0\n0,3\n' > entrada.csv
{
  echo '$ maned-serve 12_api_camada_worker2.mnd --port 8080'
  echo; echo '$ curl -s localhost:8080/health'; curl -s localhost:8080/health; echo
  echo; echo "\$ curl -s -X POST localhost:8080/run.json -d '{}'"; curl -s -X POST localhost:8080/run.json -d '{}'; echo
  echo; echo "\$ curl -s -X POST localhost:8080/run.json -d '{\"x\": [[1,1],[2,0]]}'"; curl -s -X POST localhost:8080/run.json -d '{"x": [[1,1],[2,0]]}'; echo
  echo; echo '$ curl -s -X POST localhost:8080/run -F x=@entrada.csv'; curl -s -X POST localhost:8080/run -F x=@entrada.csv
} > "$out"
kill $srv 2>/dev/null; rm -f entrada.csv resultado.csv
if grep -qF '"resultado":[[8,10],[6,0]]' "$out"; then echo "ok    12_api_camada_worker2.mnd"; else echo "FALHA 12_api_camada_worker2.mnd"; falhas=1; fi

# Caso 13: o tutorial PCA da pasta, conferido contra as respostas do numpy.
out="$SAIDAS/13_pca_check.txt"
{ echo '$ sh tutorials/PCA-tutorial/check/check.sh'; sh ../../tutorials/PCA-tutorial/check/check.sh 2>&1; } > "$out"
if grep -qF "RESULT: all checks passed" "$out"; then echo "ok    13 tutorial PCA"; else echo "FALHA 13 tutorial PCA"; falhas=1; fi

[ "$falhas" = 0 ] && echo "RESULTADO: todos os casos passaram" || { echo "RESULTADO: houve falha"; exit 1; }
