#!/usr/bin/env bash
# Sobe o laboratorio Maned: rede local (br0 + DHCP) e os workers Bark worker1 e worker2 em QEMU.
# Opcional: XLM=1 sobe tambem o worker XLM-R (maned-xlm-usb.img), que precisa de 8 GB de RAM para ficar pronto.
#
# Requisitos (Ubuntu/Debian, como root): qemu-system-x86, iproute2, dnsmasq-base, python3-pil,
# e na pasta IMGS as imagens oficiais conferidas com SHA256SUMS:
#   bark-usb.img  (e maned-xlm-usb.img se XLM=1)
# As senhas dos workers vem de ~/.config/maned/bark.env (MANED_WORKER1_PASS, MANED_WORKER2_PASS).
#
#   sudo -E env PATH="$PATH" BARK_ENV="$HOME/.config/maned/bark.env" bash lab/subir_lab.sh
# Opcoes: XLM=1 (sobe o worker XLM-R), RAM_XLM=8192 (RAM dele em MB; 8192 e o minimo que passa na checagem),
#         SMP_XLM=4 (nucleos do worker XLM-R),
#         TELA=1 (uma janela com a tela de cada worker).
set -euo pipefail
AQUI=$(cd "$(dirname "$0")" && pwd)
IMGS=${IMGS:-$AQUI/imgs}
ESTADO=${ESTADO:-$AQUI/estado}
RAM_XLM=${RAM_XLM:-2048}
SMP_XLM=${SMP_XLM:-2}
# Com KVM (Linux com virtualizacao ligada, ou WSL2 com virtualizacao aninhada) a VM roda em velocidade nativa.
# Sem KVM o QEMU emula a CPU (TCG): funciona, so que mais devagar.
# lost_tick_policy=discard: o Bark mede a velocidade do processador contando ticks do PIT. Com o padrao
# (delay) o KVM reentrega de uma vez os ticks atrasados e a medida sai ate 30 vezes menor que a real;
# com ela errada, todos os prazos do Bark encolhem e o disco do xlm "estoura o tempo" no meio da gravacao.
if [ -w /dev/kvm ]; then ACEL="-accel kvm -cpu host -global kvm-pit.lost_tick_policy=discard"; else ACEL="-cpu max"; fi
mkdir -p "$ESTADO"
. "${BARK_ENV:-$HOME/.config/maned/bark.env}"
# bark.env de antes da troca de nomes (rex -> worker1, bob -> worker2): aceita as variaveis antigas
MANED_WORKER1_PASS=${MANED_WORKER1_PASS:-${MANED_REX_PASS:-}}
MANED_WORKER2_PASS=${MANED_WORKER2_PASS:-${MANED_BOB_PASS:-}}

# 0. Se o laboratorio ja estava no ar, desliga antes de subir de novo.
bash "$AQUI/parar_lab.sh" >/dev/null 2>&1 || true

# 1. Rede: bridge br0 (controlador = 10.0.0.1) e uma tap por maquina.
ip link show br0 >/dev/null 2>&1 || {
  ip link add br0 type bridge
  ip addr add 10.0.0.1/24 dev br0
  ip link set br0 up
}
for t in tap0 tap1 tap2; do
  ip link show $t >/dev/null 2>&1 || { ip tuntap add dev $t mode tap; ip link set $t master br0; ip link set $t up; }
done
# Broadcast de descoberta (UDP 4781) sai pela br0, mesmo com outra placa de rede como rota padrao.
ip route replace 255.255.255.255/32 dev br0

# 2. DHCP com IP fixo por MAC.
dnsmasq --conf-file="$AQUI/dnsmasq.conf" --dhcp-leasefile="$ESTADO/dnsmasq.leases" \
        --log-facility="$ESTADO/dnsmasq.log" --pid-file="$ESTADO/dnsmasq.pid"

# 3. Uma VM por worker. Cada uma tem sua copia da imagem: um "pendrive" por maquina.
sobe() {  # nome tap final_do_mac imagem ram nucleos [extra...]
  local nome=$1 tap=$2 mac=$3 img=$4 ram=$5 smp=$6; shift 6
  cp "$img" "$ESTADO/$nome.img"
  rm -f "$ESTADO/$nome-serial.log"
  local args=(-name "$nome" -m "$ram" -smp "$smp" $ACEL
    -drive file="$ESTADO/$nome.img",format=raw,if=ide "$@"
    -netdev tap,id=n0,ifname="$tap",script=no,downscript=no
    -device rtl8139,netdev=n0,mac=52:54:00:00:00:$mac
    -vga std -monitor unix:/tmp/$nome.mon,server,nowait
    -chardev socket,id=s0,path=/tmp/$nome.ser,server=on,wait=off,logfile="$ESTADO/$nome-serial.log"
    -serial chardev:s0 -pidfile "$ESTADO/$nome.pid")
  if [ "${TELA:-0}" = 1 ]; then
    # Com janela o QEMU nao usa -daemonize: roda em segundo plano pelo shell.
    setsid qemu-system-x86_64 "${args[@]}" -display gtk >"$ESTADO/$nome-qemu.log" 2>&1 </dev/null &
    local pid=$!
    sleep 3
    if kill -0 "$pid" 2>/dev/null; then echo "subiu: $nome (com janela)"; return; fi
    echo "aviso: a janela do $nome nao abriu (veja $ESTADO/$nome-qemu.log); subindo sem janela"
  fi
  qemu-system-x86_64 "${args[@]}" -display none -daemonize
  echo "subiu: $nome"
}
espera_texto() {  # arquivo texto segundos
  for _ in $(seq 1 "$3"); do grep -q -- "$2" "$1" 2>/dev/null && return 0; sleep 1; done
  echo "aviso: '$2' nao apareceu em $1 em $3 s"; return 1
}
sobe worker1 tap0 21 "$IMGS/bark-usb.img" 1024 2
sobe worker2 tap1 22 "$IMGS/bark-usb.img" 1024 2
if [ "${XLM:-0}" = 1 ]; then
  # o disco do xlm guarda o modelo provisionado; ele e mantido entre uma subida e outra.
  # cache=unsafe: as gravacoes vao para o cache do Linux sem esperar o fsync do disco virtual do WSL,
  # assim a gravacao de 1,85 GB do modelo nao fica esperando cada escrita chegar ao disco do Windows.
  [ -f "$ESTADO/xlm-disk.qcow2" ] || qemu-img create -f qcow2 "$ESTADO/xlm-disk.qcow2" 8G >/dev/null
  # com KVM a RAM do xlm e reservada inteira na partida (-mem-prealloc): sem pausas para alocar memoria depois
  PREALOCA=(); [ -w /dev/kvm ] && PREALOCA=(-mem-prealloc)
  sobe xlm tap2 23 "$IMGS/maned-xlm-usb.img" "$RAM_XLM" "$SMP_XLM" "${PREALOCA[@]}" \
    -drive file="$ESTADO/xlm-disk.qcow2",if=none,id=d0,cache=unsafe -device ahci,id=ahci0 -device ide-hd,drive=d0,bus=ahci0.0
fi
# o painel ao vivo (PAINEL.bat) roda como usuario comum e le os logs seriais: a senha aparece neles so como ****
chmod -f a+r "$ESTADO"/*-serial.log || true

# 4. Primeiro boot em modo setup: alias, usuario e senha, digitados no teclado de cada VM.
espera_texto "$ESTADO/worker1-serial.log" "alias \[" 120 || true
python3 "$AQUI/digitar_na_vm.py" /tmp/worker1.mon worker1 maned "$MANED_WORKER1_PASS"
espera_texto "$ESTADO/worker2-serial.log" "alias \[" 120 || true
python3 "$AQUI/digitar_na_vm.py" /tmp/worker2.mon worker2 maned "$MANED_WORKER2_PASS"
# o painel ao vivo (PAINEL.bat, usuario comum) tira a foto da tela de cada VM pelo monitor do QEMU
dono=$(stat -c %u "${BARK_ENV:-$HOME/.config/maned/bark.env}" 2>/dev/null || echo 0)
chown -f "$dono" /tmp/worker1.mon /tmp/worker2.mon /tmp/xlm.mon || true

# 5. Espera o DHCP e confere pela rede.
for ip in 10.0.0.21 10.0.0.22; do
  for _ in $(seq 1 120); do curl -s --max-time 2 "http://$ip:4780/api/status" >/dev/null && break; sleep 1; done
  curl -s "http://$ip:4780/api/status" | python3 -c 'import sys,json; s=json.load(sys.stdin); print(s["alias"], "ok,", s["jobs_capacity"], "slots,", len(s["ops"]), "operacoes")'
done
maned-run devices --timeout 2000
