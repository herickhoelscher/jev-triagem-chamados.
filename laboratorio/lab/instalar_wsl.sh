#!/usr/bin/env bash
# Instala tudo no Ubuntu (WSL2) e roda os 13 casos, em fases.
#
# O INSTALAR_E_RODAR.bat chama as fases nesta ordem. As de root rodam com "wsl -u root",
# que nao pede senha; as de usuario rodam com o seu usuario do Ubuntu.
#   pacotes     (root)     qemu, dnsmasq e o resto pelo apt
#   usuario     (usuario)  toolchain Maned 0.4.3 em ~/.local/bin, copia do laboratorio para
#                          ~/maned-lang-docs, imagens dos workers e senhas em ~/.config/maned/bark.env
#   subir       (root)     sobe worker1, worker2 e xlm (TELA=1 abre uma janela por worker)
#   rodar       (usuario)  roda os 13 casos e copia as saidas para laboratorio\saidas_pc no Windows
#   fotos       (root)     salva a tela de cada worker em laboratorio\saidas_pc\telas
#   apresentar  (usuario)  modo apresentacao, caso a caso
# Na mao, no Ubuntu, com sudo:  bash lab/instalar_wsl.sh tudo
set -euo pipefail
FASE=${1:-tudo}
VERSAO=0.4.3
REL=https://github.com/FabianoDicheti/maned/releases/download/v$VERSAO
ORIGEM=$(cd "$(dirname "$0")/../.." && pwd)          # a pasta maned-lang-docs de onde o script foi chamado
VOLTA=$ORIGEM/laboratorio/saidas_pc
mkdir -p "$VOLTA"
if [ "$(id -u)" = 0 ]; then
  # As fases de root usam a casa do usuario do Ubuntu: a fase "usuario" anota qual e.
  CASA=$(cat "$VOLTA/.casa_wsl" 2>/dev/null || true)
  [ -n "$CASA" ] || CASA=$(getent passwd 1000 | cut -d: -f6)   # o usuario padrao do WSL
else
  CASA=$HOME
fi
DESTINO=$CASA/maned-lang-docs
LAB=$DESTINO/laboratorio
export PATH="$CASA/.local/bin:$PATH"
if [ "$FASE" = pacotes ] || [ "$FASE" = tudo ]; then : > "$VOLTA/instalacao.log"; fi
chmod -f a+rwX "$VOLTA" "$VOLTA/instalacao.log" 2>/dev/null || true
exec > >(tee -a "$VOLTA/instalacao.log") 2>&1

pacotes() {
  echo "== [1/5] Pacotes do Ubuntu"
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    qemu-system-x86 qemu-utils iproute2 dnsmasq-base python3-pil curl rsync openssl >/dev/null
  echo "ok"
}

usuario() {
  echo "$HOME" > "$VOLTA/.casa_wsl"
  echo "== [2/5] Toolchain Maned $VERSAO"
  if maned-run --version 2>/dev/null | grep -q "$VERSAO"; then
    echo "ja instalado: $(maned-run --version | head -1)"
  else
    local tmp pacote
    tmp=$(mktemp -d)
    pacote=maned-$VERSAO-x86_64-unknown-linux-gnu.tar.gz
    curl -fsSL -o "$tmp/$pacote" "$REL/$pacote"
    curl -fsSL -o "$tmp/SHA256SUMS" "$REL/SHA256SUMS"
    (cd "$tmp" && sha256sum -c SHA256SUMS --ignore-missing)
    tar -xzf "$tmp/$pacote" -C "$tmp"
    mkdir -p "$HOME/.local/bin"
    cp "$tmp"/maned-$VERSAO-x86_64-unknown-linux-gnu/bin/* "$HOME/.local/bin/"
    rm -rf "$tmp"
    grep -q '.local/bin' "$HOME/.bashrc" 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
    maned-run --version | head -1
  fi

  echo "== [3/5] Laboratorio em $LAB, imagens e senhas"
  mkdir -p "$DESTINO/tutorials"
  rsync -a --delete --exclude 'lab/imgs/' --exclude 'lab/estado/' --exclude 'saidas_pc/' \
    "$ORIGEM/laboratorio/" "$LAB/"
  rsync -a --delete "$ORIGEM/tutorials/PCA-tutorial/" "$DESTINO/tutorials/PCA-tutorial/"
  find "$LAB" -name '*.sh' -exec sed -i 's/\r$//' {} +
  mkdir -p "$LAB/lab/imgs"
  (
    cd "$LAB/lab/imgs"
    curl -fsSL -o SHA256SUMS "$REL/SHA256SUMS"
    for f in bark-usb.img maned-xlm-usb.img; do
      if ! grep " $f\$" SHA256SUMS | sha256sum -c --status - 2>/dev/null; then
        echo "baixando $f"
        curl -fsSL -o "$f" "$REL/$f"
      fi
    done
    sha256sum -c SHA256SUMS --ignore-missing
  )
  if [ -f "$HOME/.config/maned/bark.env" ]; then
    echo "senhas: ja existe ~/.config/maned/bark.env"
    # nomes antigos das VMs (rex e bob): so o nome da variavel muda, a senha fica
    sed -i -E 's/^(export )?MANED_REX_PASS=/\1MANED_WORKER1_PASS=/; s/^(export )?MANED_BOB_PASS=/\1MANED_WORKER2_PASS=/' "$HOME/.config/maned/bark.env"
  else
    mkdir -p "$HOME/.config/maned"
    ( umask 077
      { echo "# Senhas dos workers Bark do laboratorio (criadas pelo instalar_wsl.sh)."
        echo "export MANED_WORKER1_PASS=$(openssl rand -hex 8)"
        echo "export MANED_WORKER2_PASS=$(openssl rand -hex 8)"
      } > "$HOME/.config/maned/bark.env" )
    echo "senhas: criado ~/.config/maned/bark.env (permissao 600)"
  fi
}

subir() {
  echo "== [4/5] Subindo worker1, worker2 e xlm"
  cd "$LAB"
  BARK_ENV="$CASA/.config/maned/bark.env" XLM=1 TELA="${TELA:-0}" bash lab/subir_lab.sh
}

rodar() {
  echo "== [5/5] Rodando os casos"
  cd "$LAB"
  bash casos/rodar_todos.sh || true
  mkdir -p "$VOLTA/saidas"
  for f in saidas/0[1-9]_*.txt saidas/1[0-3]_*.txt; do cp "$f" "$VOLTA/saidas/"; done
}

fotos() {
  mkdir -p "$VOLTA/telas" "$VOLTA/saidas"
  for m in worker1 worker2 xlm; do
    python3 "$LAB/lab/foto_da_tela.py" /tmp/$m.mon "$VOLTA/telas/$m.png" >/dev/null 2>&1 || true
    cp "$LAB/lab/estado/$m-serial.log" "$VOLTA/saidas/log_$m.txt" 2>/dev/null || true
  done
  curl -s --max-time 5 http://10.0.0.23:4780/api/status | python3 -c '
import sys, json
s = json.load(sys.stdin)
print("servico:", s["service"], "| ready:", s["ready"], "|", s["status_line"])
for r in s["requirements"]:
    print(" -", r["check"].ljust(8), "ok   " if r["ok"] else "FALHA", "|", r["detail"], ("| remedio: " + r["remedy"]) if not r["ok"] else "")
' > "$VOLTA/saidas/14_xlm_status.txt" 2>/dev/null || true
  echo
  echo "Pronto. O laboratorio continua no ar."
  echo "  rodar de novo:  cd ~/maned-lang-docs/laboratorio && bash casos/rodar_todos.sh"
  echo "  apresentar:     APRESENTAR.bat, ou bash casos/apresentar.sh no Ubuntu"
  echo "  desligar:       sudo bash ~/maned-lang-docs/laboratorio/lab/parar_lab.sh"
}

case "$FASE" in
  pacotes) pacotes ;;
  usuario) usuario ;;
  subir) subir ;;
  rodar) rodar ;;
  fotos) fotos ;;
  apresentar) cd "$LAB" && bash casos/apresentar.sh "${@:2}" ;;
  tudo)
    sudo bash "$0" pacotes
    usuario
    sudo env TELA="${TELA:-0}" bash "$0" subir
    rodar
    sudo bash "$0" fotos ;;
  *) echo "fase desconhecida: $FASE"; exit 1 ;;
esac
