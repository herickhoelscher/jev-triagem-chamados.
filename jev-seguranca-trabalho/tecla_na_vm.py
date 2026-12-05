#!/usr/bin/env python3
"""Aperta teclas no teclado de uma VM QEMU, pelo monitor (comando sendkey).

Uso: tecla_na_vm.py /tmp/xlm.mon i
     tecla_na_vm.py /tmp/xlm.mon r e p l a c e ret
Cada argumento e uma tecla (nome do sendkey do QEMU), apertada uma vez, sem Enter
automatico. Serve para usar as paginas da tela do Bark ([I], [L], ...) como uma
pessoa no teclado da maquina.
"""
import socket
import sys
import time


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    s = socket.socket(socket.AF_UNIX)
    s.connect(sys.argv[1])
    s.settimeout(0.3)

    def esvaziar():
        try:
            while s.recv(65536):
                pass
        except OSError:
            pass

    time.sleep(0.3)
    esvaziar()
    for k in sys.argv[2:]:
        s.sendall(f"sendkey {k}\n".encode())
        time.sleep(0.15)
        esvaziar()
    time.sleep(0.5)
    s.close()


if __name__ == '__main__':
    main()
