#!/usr/bin/env bash
# Desliga as VMs e o DHCP do laboratorio (a bridge fica, nao atrapalha).
AQUI=$(cd "$(dirname "$0")" && pwd)
ESTADO=${ESTADO:-$AQUI/estado}
for f in "$ESTADO"/*.pid; do
  [ -f "$f" ] || continue
  kill "$(cat "$f")" 2>/dev/null && echo "parou: $(basename "$f" .pid)"
  rm -f "$f"
done
# rex e bob: os nomes antigos de worker1 e worker2 (VMs ligadas antes da troca de nome)
rm -f /tmp/{worker1,worker2,xlm,rex,bob}.{mon,ser}
