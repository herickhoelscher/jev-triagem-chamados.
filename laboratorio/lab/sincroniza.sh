#!/usr/bin/env bash
# Leva os casos e os scripts do laboratorio da pasta do Windows para a copia do Ubuntu
# (~/maned-lang-docs/laboratorio), onde as VMs e o maned-run rodam. Roda com o seu usuario, sem root.
# O PAINEL.bat e o JEV_ABRIR.bat chamam este script antes de usar o laboratorio.
#
# Tambem atualiza ~/.config/maned/bark.env da troca de nomes das VMs (rex -> worker1, bob -> worker2):
# so o nome das variaveis muda; as senhas continuam as mesmas.
set -euo pipefail
ORIGEM=$(cd "$(dirname "$0")/.." && pwd)            # a pasta laboratorio do Windows (via /mnt/c)
LAB=$HOME/maned-lang-docs/laboratorio
ENV=$HOME/.config/maned/bark.env

if [ -f "$ENV" ] && grep -qE '^(export )?MANED_(REX|BOB)_PASS=' "$ENV"; then
  sed -i -E 's/^(export )?MANED_REX_PASS=/\1MANED_WORKER1_PASS=/; s/^(export )?MANED_BOB_PASS=/\1MANED_WORKER2_PASS=/' "$ENV"
  echo "senhas: em $ENV as variaveis agora se chamam MANED_WORKER1_PASS e MANED_WORKER2_PASS"
fi

[ -d "$LAB" ] || { echo "Laboratorio nao encontrado em $LAB: rode antes o laboratorio\\INSTALAR_E_RODAR.bat"; exit 1; }
[ "$(cd "$ORIGEM" && pwd -P)" = "$(cd "$LAB" && pwd -P)" ] && exit 0   # ja esta rodando da copia do Ubuntu
# casos: a pasta do Windows manda (--delete tira os .mnd com nome antigo, como 04_offload_rex.mnd)
rsync -a --delete "$ORIGEM/casos/" "$LAB/casos/" || echo "aviso: nao consegui copiar todos os casos para $LAB/casos"
rsync -a --exclude 'imgs/' --exclude 'estado/' "$ORIGEM/lab/" "$LAB/lab/" || echo "aviso: nao consegui copiar todos os scripts para $LAB/lab"
find "$LAB/casos" "$LAB/lab" -maxdepth 1 -name '*.sh' -user "$(id -u)" -exec sed -i 's/\r$//' {} + || true
