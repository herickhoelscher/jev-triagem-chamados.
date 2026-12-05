#!/usr/bin/env python3
"""Digita texto no teclado de uma VM QEMU pelo monitor (comando sendkey).

Uso: digitar_na_vm.py /tmp/worker1.mon "worker1" "maned" "senha"
Cada argumento vira uma linha digitada seguida de Enter. Serve para responder
as tres perguntas do modo setup do Bark (alias, usuario, senha), como faria
uma pessoa no teclado da maquina.
"""
import socket
import sys
import time

ESPECIAIS = {' ': 'spc', '-': 'minus', '=': 'equal', '.': 'dot', ',': 'comma',
             '/': 'slash', '_': 'shift-minus', '@': 'shift-2', '!': 'shift-1'}


def teclas(texto):
    for ch in texto:
        if ch.isalpha():
            yield ('shift-' + ch.lower()) if ch.isupper() else ch
        elif ch.isdigit():
            yield ch
        elif ch in ESPECIAIS:
            yield ESPECIAIS[ch]
        else:
            raise SystemExit(f"caractere sem tecla mapeada: {ch!r}")


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    sock_path, linhas = sys.argv[1], sys.argv[2:]
    s = socket.socket(socket.AF_UNIX)
    s.connect(sock_path)
    s.settimeout(0.3)

    def esvaziar():
        try:
            while s.recv(65536):
                pass
        except OSError:
            pass

    time.sleep(0.3)
    esvaziar()
    for linha in linhas:
        for k in list(teclas(linha)) + ['ret']:
            s.sendall(f"sendkey {k}\n".encode())
            time.sleep(0.12)
            esvaziar()
        time.sleep(1.0)
    s.close()


if __name__ == '__main__':
    main()
