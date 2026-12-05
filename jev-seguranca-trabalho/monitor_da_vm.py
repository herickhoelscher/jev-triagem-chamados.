#!/usr/bin/env python3
"""Roda um comando no monitor de uma VM QEMU e mostra a resposta.

Uso: monitor_da_vm.py /tmp/xlm.mon "info block"
"""
import socket
import sys
import time


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    s = socket.socket(socket.AF_UNIX)
    s.connect(sys.argv[1])
    s.settimeout(0.5)

    def ler():
        dados = b''
        try:
            while True:
                parte = s.recv(65536)
                if not parte:
                    break
                dados += parte
        except OSError:
            pass
        return dados

    time.sleep(0.3)
    ler()
    s.sendall((sys.argv[2] + "\n").encode())
    time.sleep(1.0)
    saida = ler().decode(errors='replace').replace('\r', '')
    linhas = [l for l in saida.split('\n') if l.strip() and not l.startswith('(qemu)') and l.strip() != sys.argv[2]]
    print('\n'.join(linhas))
    s.close()


if __name__ == '__main__':
    main()
