#!/usr/bin/env python3
"""Salva a tela (VGA) de uma VM QEMU em PNG, pelo monitor.

Uso: foto_da_tela.py /tmp/worker1.mon telas/worker1.png
"""
import os
import socket
import sys
import tempfile
import time

from PIL import Image


def main():
    sock_path, destino = sys.argv[1], sys.argv[2]
    ppm = os.path.join(tempfile.gettempdir(), 'tela-%d.ppm' % os.getpid())
    s = socket.socket(socket.AF_UNIX)
    s.connect(sock_path)
    time.sleep(0.3)
    s.sendall(f"screendump {ppm}\n".encode())
    time.sleep(1.0)
    s.close()
    Image.open(ppm).save(destino)
    os.remove(ppm)
    print(destino)


if __name__ == '__main__':
    main()
