#!/usr/bin/env python3
"""Painel ao vivo do laboratorio Maned: as 3 VMs, os casos e o caminho de cada conta.

    PAINEL.bat                   (no Windows: abre http://localhost:8809)
    python3 lab/painel.py        (no Ubuntu, de dentro da pasta laboratorio)

O que mostra:
  - o estado de cada worker Bark (worker1 10.0.0.21, worker2 10.0.0.22, xlm 10.0.0.23), lido do /api/status;
  - os casos de laboratorio: ao rodar um, o painel roda o maned-run de verdade (com --verify),
    anima o caminho que a conta fez (PC -> VM -> PC) e mostra o resultado de cada maquina;
  - o "verify": o PC refaz a mesma conta sozinho e confere se deu igual, bit a bit;
  - as linhas que cada VM gravou no log serial durante o caso (login, pedido, job executado).
Os workers nao falam entre si: o controlador (o PC, no Ubuntu do WSL) manda e recebe tudo.

Precisa do laboratorio no ar (JEV_ABRIR.bat ou APRESENTAR.bat sobem as VMs) e das senhas dos
workers em ~/.config/maned/bark.env. Sem dependencias alem do Python 3.
"""
import json
import os
import re
import socket
import struct
import subprocess
import threading
import time
import urllib.request
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # a pasta laboratorio de onde o painel roda
LAB = os.environ.get("LAB", os.path.join(HOME, "maned-lang-docs", "laboratorio"))
if not os.path.isdir(os.path.join(LAB, "casos")):
    LAB = AQUI
CASOS = os.path.join(LAB, "casos")
ESTADO = os.path.join(LAB, "lab", "estado")
BARK_ENV = os.path.join(HOME, ".config", "maned", "bark.env")
PORT = int(os.environ.get("PAINEL_PORT", "8809"))
FAKE = os.environ.get("PAINEL_FAKE", "")          # pasta com saidas gravadas: so para testar a tela sem as VMs
VMS = [("worker1", "10.0.0.21"), ("worker2", "10.0.0.22"), ("xlm", "10.0.0.23")]
LOCK = threading.Lock()
TELAS = os.path.join(HOME, ".cache", "maned-painel")   # pasta do usuario onde o QEMU grava a foto da tela
CACHE_TELA = {}                                        # nome -> (instante, png)
LOCK_TELA = {n: threading.Lock() for n, _ in VMS}

# O que cada caso mostra e o caminho da conta. Cada passo e um grupo de envios ao mesmo tempo:
# (de, para, texto, saida) - "saida" e o nome do resultado que viaja na volta.
CASOS_INFO = {
    "01": ("Primeiro programa", "Conta simples, só no PC: a notação pós-fixa da Maned, sem parênteses.",
           [[("pc", "pc", "O PC calcula sozinho: nenhuma VM participa", None)]]),
    "02": ("Camada neural", "Uma camada de rede neural (multiplicação, soma e relu) em números inteiros, no PC.",
           [[("pc", "pc", "O PC calcula a camada sozinho", None)]]),
    "03": ("Bark dentro do PC", "O mesmo código de worker, rodando numa VM que vem junto com a Maned, dentro do próprio PC.",
           [[("pc", "pc", "host = \"local\": o worker roda dentro do PC", "r")]]),
    "04": ("Uma conta no worker1", "A multiplicação de matrizes sai do PC, roda no worker1 e volta.",
           [[("pc", "worker1", "O PC manda as matrizes a e b para o worker1", None)],
            [("worker1", "pc", "O worker1 devolve a multiplicação", "resultado")]]),
    "05": ("Pipeline inteiro no worker1", "Quatro operações seguidas viajam como um único job; só o resultado final volta.",
           [[("pc", "worker1", "O PC manda o pipeline inteiro como um job", None)],
            [("worker1", "pc", "Só o resultado final volta", "resultado")]]),
    "06": ("Remoto e local juntos", "O worker1 calcula a matriz; o PC recebe e termina a conta.",
           [[("pc", "worker1", "O PC manda a conta pesada para o worker1", None)],
            [("worker1", "pc", "O worker1 devolve a matriz", "matriz_remota")],
            [("pc", "pc", "O PC soma tudo localmente", "total")]]),
    "07": ("worker1 e worker2 ao mesmo tempo", "Dois jobs independentes: o PC manda um para cada VM em paralelo. O worker2 é achado pela rede, por broadcast.",
           [[("pc", "worker1", "O PC manda um job para o worker1", None), ("pc", "worker2", "e outro para o worker2, ao mesmo tempo", None)],
            [("worker1", "pc", "O worker1 devolve o dele", "saida_worker1"), ("worker2", "pc", "o worker2 devolve o dele", "saida_worker2")]]),
    "08": ("worker1 → PC → worker2", "Pipeline entre máquinas: o worker1 produz, o PC leva o valor, o worker2 termina. As VMs não falam direto entre si.",
           [[("pc", "worker1", "O PC manda a e b para o worker1", None)],
            [("worker1", "pc", "O worker1 devolve o intermediário", "intermediario")],
            [("pc", "worker2", "O PC repassa o intermediário para o worker2", "intermediario")],
            [("worker2", "pc", "O worker2 soma o bias, aplica relu e devolve", "resultado")]]),
    "09": ("Markov no worker2", "Cinco passos de uma cadeia de Markov viajam como um único job para o worker2.",
           [[("pc", "worker2", "O PC manda os 5 passos para o worker2", None)],
            [("worker2", "pc", "O worker2 devolve os estados", "estado_5")]]),
    "10": ("Treino nos dois", "Regressão linear com 3 taxas de aprendizado: duas no worker1 e uma no worker2, ao mesmo tempo.",
           [[("pc", "worker1", "Taxas 0,02 e 0,10 vão para o worker1", None), ("pc", "worker2", "a taxa 0,05 vai para o worker2", None)],
            [("worker1", "pc", "O worker1 devolve dois modelos", "l0"), ("worker2", "pc", "o worker2 devolve o dele", "l1")]]),
    "11": ("Fila no worker1", "Quatro jobs pesados (matrizes 192x192) entram numa fila assíncrona do worker1.",
           [[("pc", "worker1", "O PC manda 4 jobs pesados para a fila do worker1", None)],
            [("worker1", "pc", "Os resultados voltam quando ficam prontos", "s1")]]),
    "12": ("Vira uma API", "O mesmo programa vira uma API HTTP; quem chama não sabe que o worker2 faz a conta.",
           [[("pc", "pc", "Um pedido HTTP chega na API do PC (maned-serve)", None)],
            [("pc", "worker2", "A API manda a camada para o worker2", None)],
            [("worker2", "pc", "O worker2 devolve e a API responde em JSON", "resultado")]]),
}
DISPOSITIVO_CASO10 = {"m0": "worker1", "l0": "worker1", "m1": "worker2", "l1": "worker2", "m2": "worker1", "l2": "worker1"}
# caso 10: m0..m2 sao os modelos serializados (ilegiveis na tela); mostra so o erro final de cada um
ROTULOS = {"10": {"l0": "erro final, taxa 0,02", "l1": "erro final, taxa 0,05", "l2": "erro final, taxa 0,10"}}


def env_bark():
    """as senhas dos workers (MANED_WORKER1_PASS...) de ~/.config/maned/bark.env, para o maned-run"""
    env = dict(os.environ)
    env["PATH"] = os.path.join(HOME, ".local", "bin") + ":" + env.get("PATH", "")
    env["LC_ALL"] = "C"
    if os.path.exists(BARK_ENV):
        for linha in open(BARK_ENV):
            m = re.match(r"\s*(?:export\s+)?(\w+)=(.*)", linha)
            if m:
                env[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return env


def arquivo_do_caso(n):
    for f in sorted(os.listdir(CASOS)):
        if f.startswith(n + "_") and f.endswith(".mnd"):
            return f
    return None


def diagnostico():
    """onde o painel esta procurando os casos e os logs seriais (para conferir quando os logs nao aparecem)"""
    d = {"LAB": LAB, "CASOS": CASOS, "ESTADO": ESTADO, "uid": os.getuid(), "home": HOME, "bark_env": os.path.exists(BARK_ENV)}
    for nome, _ in VMS:
        p = os.path.join(ESTADO, nome + "-serial.log")
        try:
            st = os.stat(p)
            d[nome] = {"bytes": st.st_size, "modo": oct(st.st_mode & 0o777), "dono": st.st_uid, "le": os.access(p, os.R_OK)}
        except OSError as e:
            d[nome] = "%s: %s" % (type(e).__name__, e)
    try:
        d["estado_lista"] = sorted(os.listdir(ESTADO))[:40]
    except OSError as e:
        d["estado_lista"] = "%s: %s" % (type(e).__name__, e)
    return d


def lista_casos():
    out = []
    for n, (titulo, desc, passos) in CASOS_INFO.items():
        f = arquivo_do_caso(n)
        if not f:
            continue
        texto = open(os.path.join(CASOS, f), encoding="utf-8").read()
        codigo = "\n".join(l for l in texto.splitlines() if not l.lstrip().startswith("#")).strip()
        vms = sorted({x for g in passos for m in g for x in m[:2] if x != "pc"})
        out.append({"n": n, "arquivo": f, "titulo": titulo, "descricao": desc, "codigo": codigo,
                    "vms": vms, "passos": [[{"de": m[0], "para": m[1], "texto": m[2], "saida": m[3]} for m in g] for g in passos]})
    return out


def png(largura, altura, rgb):
    """PNG RGB de 8 bits, so com a biblioteca padrao (sem Pillow)"""
    linha = largura * 3
    cru = b"".join(b"\x00" + rgb[y * linha:(y + 1) * linha] for y in range(altura))

    def bloco(tipo, dados):
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0))
            + bloco(b"IDAT", zlib.compress(cru, 3)) + bloco(b"IEND", b""))


def foto_da_tela(nome):
    """a tela (VGA) da VM agora, pelo monitor do QEMU: screendump num arquivo do usuario, convertido para PNG"""
    if FAKE:
        telas = os.path.join(os.path.dirname(FAKE.rstrip("/")), "telas")
        antigo = {"worker1": "rex", "worker2": "bob"}.get(nome, nome)
        for f in (nome, antigo):
            p = os.path.join(telas, f + ".png")
            if os.path.exists(p):
                return open(p, "rb").read()
        raise FileNotFoundError("sem a tela gravada de " + nome)
    os.makedirs(TELAS, exist_ok=True)
    ppm = os.path.join(TELAS, nome + ".ppm")
    # o arquivo ja existe e e do usuario: o QEMU (root) so reescreve o conteudo, e o painel consegue ler
    with open(ppm, "wb"):
        pass
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(3)
    try:
        s.connect("/tmp/%s.mon" % nome)
        buf = b""
        while b"(qemu)" not in buf:                     # o monitor abre com uma linha de boas-vindas e o prompt
            buf += s.recv(4096) or b"(qemu)"
        s.sendall(("screendump %s\n" % ppm).encode())
        buf = b""
        while buf.count(b"(qemu)") < 1:                 # o prompt volta quando a foto foi gravada
            pedaco = s.recv(4096)
            if not pedaco:
                break
            buf += pedaco
    finally:
        s.close()
    for _ in range(20):
        d = open(ppm, "rb").read()
        m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+(\d+)\s", d)
        if m and len(d) >= m.end() + int(m.group(1)) * int(m.group(2)) * 3:
            w, h = int(m.group(1)), int(m.group(2))
            return png(w, h, d[m.end():m.end() + w * h * 3])
        time.sleep(0.05)
    raise TimeoutError("a foto da tela veio incompleta")


def tela(nome):
    with LOCK_TELA[nome]:
        t, img = CACHE_TELA.get(nome, (0, None))
        if img is not None and time.time() - t < 0.5:
            return img
        img = foto_da_tela(nome)
        CACHE_TELA[nome] = (time.time(), img)
        return img


def status_vm(nome, ip):
    if FAKE:
        return {"nome": nome, "ip": ip, "online": True, "ready": True, "linha": "ready (teste)"}
    try:
        with urllib.request.urlopen("http://%s:4780/api/status" % ip, timeout=1.5) as r:
            s = json.loads(r.read().decode())
        # worker1 e worker2 (Bark puro) respondem "ready": false porque nao carregam modelo; para eles, responder ja e estar pronto.
        # O xlm so fica pronto depois de carregar o modelo XLM-R.
        pronta = bool(s.get("ready")) if nome == "xlm" else True
        return {"nome": nome, "ip": ip, "online": True, "ready": pronta, "linha": s.get("status_line", ""),
                "slots": s.get("jobs_capacity"), "ops": len(s.get("ops") or []), "nucleos": s.get("cores_online")}
    except Exception as e:
        return {"nome": nome, "ip": ip, "online": False, "ready": False, "linha": "sem resposta (%s)" % type(e).__name__}


CACHE_STATUS = [0.0, None]
LOCK_STATUS = threading.Lock()


def status_todas():
    """o estado das VMs, consultado no maximo a cada 25 s: cada consulta vira duas linhas no log da tela da VM,
    e varias abas do painel abertas ao mesmo tempo encheriam esse log"""
    with LOCK_STATUS:
        if CACHE_STATUS[1] is not None and time.time() - CACHE_STATUS[0] < 25:
            return CACHE_STATUS[1]
        CACHE_STATUS[1] = status_agora()
        CACHE_STATUS[0] = time.time()
        return CACHE_STATUS[1]


def status_agora():
    res = [None] * len(VMS)

    def um(i, nome, ip):
        res[i] = status_vm(nome, ip)
    ts = [threading.Thread(target=um, args=(i, n, ip)) for i, (n, ip) in enumerate(VMS)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return res


def tamanhos_logs():
    t = {}
    for nome, _ in VMS:
        p = os.path.join(ESTADO, nome + "-serial.log")
        try:
            t[nome] = os.path.getsize(p)
        except OSError:
            t[nome] = None
    return t


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
INTERESSA = re.compile(r"\[(auth|exec|job|jobs|queue|async|perf)\]|path=/api/(?!status)")


def logs_novos(antes):
    """as linhas que cada VM gravou no log serial desde 'antes', so as do trabalho (sem o /api/status do painel)"""
    out = {}
    for nome, _ in VMS:
        p = os.path.join(ESTADO, nome + "-serial.log")
        if antes.get(nome) is None:
            out[nome] = None
            continue
        try:
            with open(p, "rb") as f:
                f.seek(antes[nome])
                novo = f.read().decode("utf-8", "replace")
        except OSError:
            out[nome] = None
            continue
        linhas = []
        for l in ANSI.sub("", novo).replace("\r", "").splitlines():
            if INTERESSA.search(l):
                linhas.append(l.replace("[INFO]", "").strip())
        out[nome] = linhas[-14:]
    return out


SAIDA = re.compile(r"^(\w+) : (\[[^\]]*\]|scalar) = \[?([^\]]*)\]?$")


def interpreta(stdout, n, arquivo):
    """as saidas do maned-run por fluxo, com a maquina que calculou cada uma"""
    texto = open(os.path.join(CASOS, arquivo), encoding="utf-8").read()
    dispositivo = {m.group(1): m.group(2).split(",")[0].strip()
                   for m in re.finditer(r"calc::[\w:]+\s+(\w+)\([^)]*\)\s*@device\(([^)]*)\)", texto)}
    fluxos, atual = [], None
    for linha in stdout.splitlines():
        m = re.match(r"^flow '(\w+)' outputs:", linha)
        if m:
            atual = {"fluxo": m.group(1), "maquina": dispositivo.get(m.group(1), "pc"), "saidas": []}
            if atual["maquina"] == "vm1":
                atual["maquina"] = "pc"
            fluxos.append(atual)
            continue
        m = SAIDA.match(linha.strip())
        if m and atual is not None:
            forma = m.group(2)
            valores = [v.strip() for v in m.group(3).split(",") if v.strip()]
            dims = [int(x) for x in re.findall(r"\d+", forma)] if forma != "scalar" else []
            nome = m.group(1)
            maquina = DISPOSITIVO_CASO10.get(nome, atual["maquina"]) if n == "10" else atual["maquina"]
            if n == "10" and nome.startswith("m"):
                continue
            atual["saidas"].append({"nome": nome, "forma": forma, "dims": dims, "valores": valores, "maquina": maquina,
                                    "rotulo": ROTULOS.get(n, {}).get(nome, "")})
    v = re.search(r"^verify: (\w+)(.*)$", stdout, re.M)
    return fluxos, (v.group(1) if v else None)


def roda_api(env):
    """caso 12: o programa vira uma API (maned-serve) e um pedido HTTP passa por ela"""
    srv = subprocess.Popen(["maned-serve", "12_api_camada_worker2.mnd", "--port", "8080"], cwd=CASOS, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=0.5).read()
                break
            except Exception:
                time.sleep(0.1)
        corpo = json.dumps({"x": [[1, 1], [2, 0]]}).encode()
        req = urllib.request.Request("http://127.0.0.1:8080/run.json", data=corpo, method="POST",
                                     headers={"Content-Type": "application/json"})
        resp = urllib.request.urlopen(req, timeout=20).read().decode()
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()
        try:
            os.remove(os.path.join(CASOS, "resultado.csv"))
        except OSError:
            pass
    saida = json.loads(resp)["outputs"]["resultado"]
    plano = [str(v) for linha in saida for v in linha]
    texto = ("$ maned-serve 12_api_camada_worker2.mnd --port 8080\n"
             "$ curl -s -X POST localhost:8080/run.json -d '{\"x\": [[1,1],[2,0]]}'\n" + resp)
    fluxos = [{"fluxo": "camada", "maquina": "worker2", "saidas": [{"nome": "resultado", "forma": "[%dx%d]" % (len(saida), len(saida[0])),
               "dims": [len(saida), len(saida[0])], "valores": plano, "maquina": "worker2"}]}]
    return texto, fluxos, None


def roda_caso(n):
    arquivo = arquivo_do_caso(n)
    if not arquivo:
        return {"erro": "caso %s não encontrado em %s" % (n, CASOS)}
    if FAKE:
        texto = open(os.path.join(FAKE, arquivo.replace(".mnd", ".txt")), encoding="utf-8").read()
        if n == "12":
            linhas = [l for l in texto.splitlines() if l.startswith('{"outputs"')]
            saida = json.loads(linhas[-1])["outputs"]["resultado"]
            fluxos = [{"fluxo": "camada", "maquina": "worker2", "saidas": [{"nome": "resultado", "forma": "[2x2]", "dims": [2, 2],
                       "valores": [str(v) for l in saida for v in l], "maquina": "worker2"}]}]
            verify = None
        else:
            fluxos, verify = interpreta(texto, n, arquivo)
        vms = {x for g in CASOS_INFO[n][2] for m in g for x in m[:2]}
        logs = {v: (["[http] request path=/api/auth", "[auth] login ok (alias=%s)" % v, "[http] request path=/api/execute",
                     "[exec] sync job ok: 1 tensor(s), 40 MNRS bytes"] if v in vms else []) for v, _ in VMS}
        return {"caso": n, "comando": texto.splitlines()[0], "saida": texto, "fluxos": fluxos, "verify": verify,
                "ms": 42, "logs": logs, "teste": True}
    env = env_bark()
    antes = tamanhos_logs()
    t0 = time.time()
    if n == "12":
        try:
            texto, fluxos, verify = roda_api(env)
        except Exception as e:
            return {"erro": "a API do caso 12 não respondeu: %s" % e}
        comando = "maned-serve 12_api_camada_worker2.mnd + curl"
    else:
        args = ["maned-run", arquivo] + (["--verify"] if int(n) >= 3 else [])
        comando = " ".join(args)
        try:
            r = subprocess.run(args, cwd=CASOS, env=env, capture_output=True, text=True, timeout=120)
        except FileNotFoundError:
            return {"erro": "maned-run não encontrado (~/.local/bin)"}
        except subprocess.TimeoutExpired:
            return {"erro": "o caso passou de 2 minutos sem terminar"}
        texto = r.stdout + (("\n" + r.stderr) if r.stderr.strip() else "")
        if r.returncode:
            return {"erro": "o maned-run falhou (as VMs estão no ar?)", "saida": texto}
        fluxos, verify = interpreta(r.stdout, n, arquivo)
    ms = int((time.time() - t0) * 1000)
    time.sleep(0.4)        # o log serial chega um pouco depois da resposta
    return {"caso": n, "comando": "$ " + comando, "saida": texto, "fluxos": fluxos, "verify": verify, "ms": ms,
            "logs": logs_novos(antes)}


PAGE = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Laborat&oacute;rio Maned &middot; painel ao vivo</title>
<style>
  :root{--bg:#0f1218;--card:#171b23;--ink:#e8ebf0;--muted:#98a2b3;--line:#2a303b;--pc:#8b9bb4;
        --worker1:#f59e0b;--worker2:#38bdf8;--xlm:#a78bfa;--ok:#4ade80;--bad:#f87171;--code:#11151c}
  *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 -apple-system,"Segoe UI",Roboto,sans-serif}
  .wrap{max-width:1500px;margin:0 auto;padding:22px 20px 60px}
  h1{font-size:26px;margin:0} .sub{color:var(--muted);margin:4px 0 18px}
  .teste{background:#7c2d12;color:#fff;padding:6px 12px;border-radius:8px;font-weight:700;display:inline-block;margin-bottom:10px}
  .grid{display:grid;grid-template-columns:1.25fr 1fr;gap:18px} @media(max-width:980px){.grid{grid-template-columns:1fr}}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px}
  .card h2{font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:0 0 10px}
  svg text{font-family:inherit}
  .passo{font-size:20px;font-weight:600;min-height:32px;margin-top:8px}
  .passo small{color:var(--muted);font-weight:500;font-size:14px;margin-right:8px}
  .casos{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
  .casos button{background:transparent;border:1px solid var(--line);color:var(--ink);border-radius:10px;padding:8px 10px;text-align:left;cursor:pointer;font:inherit}
  .casos button b{display:block;font-size:13px;color:var(--muted)} .casos button span{font-size:15px;font-weight:600}
  .casos button[aria-pressed=true]{border-color:var(--ink);background:#222836}
  .casos button.destaque b::after{content:" \2605";color:var(--worker1)}
  .desc{margin:14px 0 10px;font-size:16px}
  .go{background:var(--ok);color:#06210f;border:0;border-radius:10px;padding:12px 22px;font:inherit;font-weight:800;cursor:pointer;font-size:17px}
  .go:disabled{opacity:.5;cursor:progress} .ghost{background:transparent;border:1px solid var(--line);color:var(--ink);border-radius:10px;padding:11px 16px;font:inherit;cursor:pointer;margin-left:8px}
  pre{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:12px;overflow:auto;font-size:13px;line-height:1.45;margin:8px 0 0;color:#cfd6e0}
  details summary{cursor:pointer;color:var(--muted);margin-top:10px}
  .res{display:flex;flex-wrap:wrap;gap:12px;margin-top:12px}
  .fl{border:1px solid var(--line);border-radius:12px;padding:10px 12px;min-width:150px;flex:1}
  .tag{display:inline-block;font-size:12px;font-weight:800;padding:2px 9px;border-radius:999px;color:#0b0e13;text-transform:uppercase;letter-spacing:.04em}
  .t-pc{background:var(--pc)} .t-worker1{background:var(--worker1)} .t-worker2{background:var(--worker2)} .t-xlm{background:var(--xlm)}
  .fl .nome{display:block;color:var(--muted);font-size:13px;margin-top:4px} .forma{color:var(--muted);font-size:13px}
  .mat{display:grid;width:max-content;gap:4px;margin-top:8px} .mat div{background:#0b0e13;border:1px solid var(--line);border-radius:6px;padding:4px 10px;text-align:right;font-variant-numeric:tabular-nums;font-size:18px;font-weight:700;min-width:54px}
  .vals{font-variant-numeric:tabular-nums;font-size:15px;margin-top:6px;word-break:break-all}
  .ver{margin-top:14px;padding:12px 14px;border-radius:12px;font-weight:700;font-size:17px}
  .ver.ok{background:rgba(74,222,128,.13);color:var(--ok)} .ver.no{background:rgba(248,113,113,.13);color:var(--bad)}
  .ver small{display:block;font-weight:500;color:var(--muted);font-size:14px;margin-top:2px}
  .logs{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:12px} @media(max-width:980px){.logs{grid-template-columns:1fr}}
  .lg h3{margin:0 0 6px;font-size:14px} .lg pre{margin:0;font-size:12px;min-height:60px;white-space:pre-wrap}
  .err{color:var(--bad);font-weight:700;white-space:pre-wrap}
  .telas{display:grid;grid-template-columns:repeat(3,1fr);gap:12px} @media(max-width:980px){.telas{grid-template-columns:1fr}}
  .telas figure{margin:0;border:2px solid var(--line);border-radius:12px;overflow:hidden;background:#000;transition:border-color .2s,box-shadow .2s}
  .telas figcaption{display:flex;justify-content:space-between;padding:6px 10px;background:var(--card);font-size:14px}
  .telas figcaption span{color:var(--muted)}
  .telas img{width:100%;display:block;aspect-ratio:720/400;object-fit:contain;background:#000}
  .telas .semtela{aspect-ratio:720/400;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:14px;padding:12px;text-align:center}
  .telas [hidden]{display:none !important}
  .telas figure.ativa{box-shadow:0 0 0 3px var(--cor), 0 0 24px var(--cor)}
  .meta{color:var(--muted);font-size:14px;margin-top:8px}
</style></head><body><div class="wrap">
<div id="teste"></div>
<h1>Laborat&oacute;rio Maned &middot; 3 m&aacute;quinas na mesma rede</h1>
<div class="sub">O PC (controlador, no Ubuntu) manda as contas; as VMs Bark calculam e devolvem. As VMs n&atilde;o falam direto entre si: tudo passa pelo controlador.</div>
<div class="grid">
  <div class="card">
    <h2>A rede</h2>
    <svg id="rede" viewBox="0 12 700 394" width="100%">
      <defs>
        <marker id="seta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#4b5563"/></marker>
      </defs>
      <path id="p-worker1" d="M300 118 C 220 190, 130 200, 120 262" fill="none" stroke="#3a4250" stroke-width="2"/>
      <path id="p-worker2" d="M350 118 L 350 262" fill="none" stroke="#3a4250" stroke-width="2"/>
      <path id="p-xlm" d="M400 118 C 480 190, 570 200, 580 262" fill="none" stroke="#3a4250" stroke-width="2" stroke-dasharray="5 6"/>
      <g id="b-pc"><rect x="230" y="22" width="240" height="96" rx="14" fill="#1d2330" stroke="#8b9bb4" stroke-width="2"/>
        <text x="350" y="56" text-anchor="middle" fill="#e8ebf0" font-size="20" font-weight="700">PC &middot; controlador</text>
        <text x="350" y="80" text-anchor="middle" fill="#98a2b3" font-size="14">Ubuntu (WSL) &middot; maned-run</text>
        <text x="350" y="102" text-anchor="middle" fill="#98a2b3" font-size="13">10.0.0.1</text></g>
      <g id="b-worker1"><rect x="30" y="262" width="180" height="110" rx="14" fill="#1d2330" stroke="#f59e0b" stroke-width="2"/>
        <text x="120" y="294" text-anchor="middle" fill="#f59e0b" font-size="22" font-weight="800">worker1</text>
        <text x="120" y="316" text-anchor="middle" fill="#98a2b3" font-size="13">VM 1 &middot; 10.0.0.21</text>
        <circle id="s-worker1" cx="60" cy="342" r="7" fill="#4b5563"/><text id="t-worker1" x="74" y="347" fill="#98a2b3" font-size="13">...</text></g>
      <g id="b-worker2"><rect x="260" y="262" width="180" height="110" rx="14" fill="#1d2330" stroke="#38bdf8" stroke-width="2"/>
        <text x="350" y="294" text-anchor="middle" fill="#38bdf8" font-size="22" font-weight="800">worker2</text>
        <text x="350" y="316" text-anchor="middle" fill="#98a2b3" font-size="13">VM 2 &middot; 10.0.0.22</text>
        <circle id="s-worker2" cx="290" cy="342" r="7" fill="#4b5563"/><text id="t-worker2" x="304" y="347" fill="#98a2b3" font-size="13">...</text></g>
      <g id="b-xlm"><rect x="490" y="262" width="180" height="110" rx="14" fill="#1d2330" stroke="#a78bfa" stroke-width="2"/>
        <text x="580" y="294" text-anchor="middle" fill="#a78bfa" font-size="22" font-weight="800">xlm</text>
        <text x="580" y="316" text-anchor="middle" fill="#98a2b3" font-size="13">VM 3 &middot; modelo XLM-R (Jev)</text>
        <circle id="s-xlm" cx="520" cy="342" r="7" fill="#4b5563"/><text id="t-xlm" x="534" y="347" fill="#98a2b3" font-size="13">...</text></g>
      <text id="v-worker1" x="120" y="398" text-anchor="middle" fill="#f59e0b" font-size="17" font-weight="700"></text>
      <text id="v-worker2" x="350" y="398" text-anchor="middle" fill="#38bdf8" font-size="17" font-weight="700"></text>
      <text id="v-xlm" x="580" y="398" text-anchor="middle" fill="#a78bfa" font-size="17" font-weight="700"></text>
      <g id="pacotes"></g>
    </svg>
    <div class="passo" id="passo">Escolha um caso e clique em Rodar.</div>
  </div>
  <div class="card">
    <h2>Os casos</h2>
    <div class="casos" id="casos"></div>
    <div class="desc" id="desc"></div>
    <button class="go" id="rodar" disabled>Rodar o caso</button><button class="ghost" id="repetir" hidden>Repetir anima&ccedil;&atilde;o</button>
    <details><summary>ver o c&oacute;digo do caso (.mnd)</summary><pre id="codigo"></pre></details>
  </div>
</div>
<div class="card" style="margin-top:18px">
  <h2>A tela de cada VM, ao vivo</h2>
  <div class="telas">
    <figure id="f-worker1" style="--cor:#f59e0b"><figcaption><b style="color:#f59e0b">worker1</b><span>VM 1 &middot; 10.0.0.21</span></figcaption><img id="img-worker1" alt="tela do worker1" hidden><div class="semtela" id="st-worker1">carregando...</div></figure>
    <figure id="f-worker2" style="--cor:#38bdf8"><figcaption><b style="color:#38bdf8">worker2</b><span>VM 2 &middot; 10.0.0.22</span></figcaption><img id="img-worker2" alt="tela do worker2" hidden><div class="semtela" id="st-worker2">carregando...</div></figure>
    <figure id="f-xlm" style="--cor:#a78bfa"><figcaption><b style="color:#a78bfa">xlm</b><span>VM 3 &middot; 10.0.0.23 &middot; Jev</span></figcaption><img id="img-xlm" alt="tela do xlm" hidden><div class="semtela" id="st-xlm">carregando...</div></figure>
  </div>
</div>
<div class="card" style="margin-top:18px" id="resultado" hidden>
  <h2>Resultado de cada m&aacute;quina</h2>
  <div class="res" id="fluxos"></div>
  <div id="verify"></div>
  <div class="meta" id="meta"></div>
  <h2>O que cada VM registrou no log durante o caso</h2>
  <div class="logs" id="logs"></div>
  <details><summary>sa&iacute;da completa do maned-run</summary><pre id="bruto"></pre></details>
</div>
</div>
<script>
const $ = s => document.querySelector(s);
const COR = {pc:'#8b9bb4', worker1:'#f59e0b', worker2:'#38bdf8', xlm:'#a78bfa'};
const NOME = {pc:'PC', worker1:'worker1', worker2:'worker2', xlm:'xlm'};
const DESTAQUE = ['04','07','08','10'];
let CASOS = [], atual = null, ultimo = null, animando = false;
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function status(){
  try{
    const vs = await (await fetch('/api/vms')).json();
    vs.forEach(v => {
      $('#s-'+v.nome).setAttribute('fill', v.ready ? '#4ade80' : (v.online ? '#fbbf24' : '#f87171'));
      $('#t-'+v.nome).textContent = v.ready ? 'pronta' + (v.slots ? ' · ' + v.slots + ' slots' : '') : (v.online ? 'subindo' : 'fora do ar');
    });
  }catch(e){}
}

function escolhe(c){
  atual = c;
  document.querySelectorAll('#casos button').forEach(b => b.setAttribute('aria-pressed', b.dataset.n === c.n));
  $('#desc').textContent = c.descricao;
  $('#fluxos').innerHTML = ''; $('#verify').innerHTML = ''; $('#resultado').hidden = true; rotulosVM(null);
  $('#codigo').textContent = c.codigo;
  $('#rodar').disabled = false;
  $('#passo').innerHTML = '<small>caso ' + c.n + '</small>' + esc(c.titulo);
}

function caminho(de, para){
  if(de === 'pc' && para !== 'pc') return {p: $('#p-'+para), ida: true};
  if(para === 'pc' && de !== 'pc') return {p: $('#p-'+de), ida: false};
  return null;
}

function valorDe(saida){
  if(!saida || !ultimo || !ultimo.fluxos) return '';
  for(const f of ultimo.fluxos) for(const s of f.saidas) if(s.nome === saida){
    const v = s.valores.slice(0, 4).join(' ');
    return v + (s.valores.length > 4 ? ' …' : '');
  }
  return '';
}

function brilha(nome, on){
  const f = document.getElementById('f-' + nome);
  if(f) f.classList.toggle('ativa', on);
  const r = document.querySelector('#b-'+nome+' rect');
  if(r) r.setAttribute('stroke-width', on ? 5 : 2);
}

async function anda(m, dur){
  const c = caminho(m.de, m.para);
  const g = $('#pacotes');
  const cor = COR[m.de === 'pc' ? m.para : m.de] || COR.pc;
  brilha(m.de, true); brilha(m.para, true);
  if(!c){ await sleep(dur); brilha(m.de, false); brilha(m.para, false); return; }
  const len = c.p.getTotalLength();
  const ns = 'http://www.w3.org/2000/svg';
  const bola = document.createElementNS(ns, 'circle'); bola.setAttribute('r', 11); bola.setAttribute('fill', cor);
  const rot = document.createElementNS(ns, 'text'); rot.setAttribute('fill', '#e8ebf0'); rot.setAttribute('font-size', '15'); rot.setAttribute('font-weight', '700');
  rot.textContent = m.saida && !c.ida ? valorDe(m.saida) : (m.saida ? valorDe(m.saida) : '');
  g.appendChild(bola); g.appendChild(rot);
  const t0 = performance.now();
  await new Promise(res => {
    function passo(t){
      let k = Math.min(1, (t - t0) / dur); const e = k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2)/2;
      const pt = c.p.getPointAtLength((c.ida ? e : 1 - e) * len);
      bola.setAttribute('cx', pt.x); bola.setAttribute('cy', pt.y);
      rot.setAttribute('x', pt.x + 16); rot.setAttribute('y', pt.y - 12);
      if(k < 1) requestAnimationFrame(passo); else res();
    }
    requestAnimationFrame(passo);
  });
  await sleep(250); g.removeChild(bola); g.removeChild(rot);
  brilha(m.de, false); brilha(m.para, false);
}

async function anima(c){
  animando = true; $('#repetir').hidden = true;
  const total = c.passos.length;
  for(let i = 0; i < total; i++){
    const grupo = c.passos[i];
    $('#passo').innerHTML = '<small>' + (i+1) + '/' + total + '</small>' + esc(grupo.map(m => m.texto).join('; '));
    await Promise.all(grupo.map(m => anda(m, 1500)));
    await sleep(300);
  }
  $('#passo').innerHTML = ultimo && ultimo.verify === 'PASS' ? '<small>fim</small>Conferido: o PC refez a conta e deu igual' : '<small>fim</small>' + esc(c.titulo);
  animando = false; $('#repetir').hidden = false;
}

function rotulosVM(r){
  ['worker1','worker2','xlm'].forEach(v => { const t = document.getElementById('v-' + v); if(t) t.textContent = ''; });
  if(!r || r.erro) return;
  const por = {};
  r.fluxos.forEach(f => f.saidas.forEach(s => { if(s.maquina !== 'pc') (por[s.maquina] = por[s.maquina] || []).push(s); }));
  Object.entries(por).forEach(([v, ss]) => {
    const t = document.getElementById('v-' + v); if(!t) return;
    const curto = s => s.valores.slice(0, 4).join(' ') + (s.valores.length > 4 ? ' \u2026' : '');
    t.textContent = '\u2191 ' + (ss.length === 1 ? '[' + curto(ss[0]) + ']' : ss.slice(0, 2).map(s => s.nome + ' ' + curto(s)).join(' \u00b7 ') + (ss.length > 2 ? ' \u2026' : ''));
  });
}

function grade(s){
  if(s.dims.length === 2 && s.dims[0] * s.dims[1] <= 16){
    return '<div class="mat" style="grid-template-columns:repeat(' + s.dims[1] + ',auto)">' + s.valores.map(v => '<div>' + esc(v) + '</div>').join('') + '</div>';
  }
  if(s.valores.length <= 4 && s.dims.length <= 1) return '<div class="mat" style="grid-template-columns:repeat(' + s.valores.length + ',auto)">' + s.valores.map(v => '<div>' + esc(v) + '</div>').join('') + '</div>';
  return '<div class="vals">' + esc(s.valores.slice(0, 15).join(', ')) + (s.valores.length > 15 ? ' …' : '') + ' <span class="forma">' + esc(s.forma) + '</span></div>';
}

function mostra(r){
  $('#resultado').hidden = false;
  if(r.erro){
    $('#fluxos').innerHTML = '<div class="err">' + esc(r.erro) + '</div>';
    $('#verify').innerHTML = ''; $('#logs').innerHTML = ''; $('#meta').textContent = '';
    $('#bruto').textContent = r.saida || ''; return;
  }
  const cards = [];
  r.fluxos.forEach(f => f.saidas.forEach(s => {
    cards.push('<div class="fl"><span class="tag t-' + s.maquina + '">' + NOME[s.maquina] + ' calculou</span><span class="nome">' + esc(f.fluxo) + ' → ' + esc(s.nome) + (s.rotulo ? ' · ' + esc(s.rotulo) : '') + '</span>' + grade(s) + '</div>');
  }));
  $('#fluxos').innerHTML = cards.join('');
  if(r.verify === 'PASS') $('#verify').innerHTML = '<div class="ver ok">Conferido bit a bit: o PC refez a mesma conta sozinho e deu exatamente o mesmo resultado (verify: PASS)<small>Como a Maned só usa números inteiros, a conta dá o mesmo resultado em qualquer máquina.</small></div>';
  else if(r.verify) $('#verify').innerHTML = '<div class="ver no">verify: ' + esc(r.verify) + '</div>';
  else $('#verify').innerHTML = '';
  $('#meta').textContent = r.comando + '  ·  ' + r.ms + ' ms do envio à resposta';
  $('#logs').innerHTML = ['worker1','worker2','xlm'].map(v => {
    const l = r.logs ? r.logs[v] : null;
    const corpo = l === null || l === undefined ? 'log não disponível' : (l.length ? l.join('\n') : '(nada: não participou deste caso)');
    return '<div class="lg"><h3 style="color:' + COR[v] + '">' + v + '</h3><pre>' + esc(corpo) + '</pre></div>';
  }).join('');
  $('#bruto').textContent = r.saida;
}

$('#rodar').onclick = async () => {
  if(!atual || animando) return;
  const b = $('#rodar'); b.disabled = true; b.textContent = 'Rodando...'; rodando = true;
  $('#passo').innerHTML = '<small>caso ' + atual.n + '</small>rodando o maned-run de verdade...';
  $('#fluxos').innerHTML = ''; $('#verify').innerHTML = ''; rotulosVM(null);
  try{ ultimo = await (await fetch('/api/rodar', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({caso: atual.n})})).json(); }
  catch(e){ ultimo = {erro: String(e)}; }
  if(!ultimo.erro) await anima(atual);
  mostra(ultimo); rotulosVM(ultimo);
  b.disabled = false; b.textContent = 'Rodar o caso'; rodando = false; ultimoCaso = Date.now();
};
$('#repetir').onclick = () => { if(atual && ultimo && !animando) anima(atual); };

fetch('/api/casos').then(r => r.json()).then(j => {
  CASOS = j.casos;
  if(j.teste) $('#teste').innerHTML = '<div class="teste">MODO DE TESTE: saídas gravadas, sem as VMs</div>';
  $('#casos').innerHTML = CASOS.map(c => '<button data-n="' + c.n + '" class="' + (DESTAQUE.includes(c.n) ? 'destaque' : '') + '"><b>caso ' + c.n + '</b><span>' + esc(c.titulo) + '</span></button>').join('');
  document.querySelectorAll('#casos button').forEach(b => b.onclick = () => escolhe(CASOS.find(c => c.n === b.dataset.n)));
});
// cada consulta ao /api/status vira duas linhas no log da tela da VM; consulta pouco, e nunca perto de um caso,
// para o log da tela mostrar o pedido do caso, nao as consultas do painel
let ultimoCaso = 0;
status(); setInterval(() => { if(!rodando && !animando && Date.now() - ultimoCaso > 60000) status(); }, 30000);

let rodando = false;
async function atualizaTela(v){
  const img = $('#img-' + v), st = $('#st-' + v);
  try{
    const r = await fetch('/api/tela/' + v + '?t=' + Date.now(), {cache: 'no-store'});
    if(!r.ok){
      const j = await r.json().catch(() => ({erro: 'sem tela'}));
      img.hidden = true; st.hidden = false; st.textContent = j.erro; return;
    }
    const url = URL.createObjectURL(await r.blob());
    const antigo = img.src;
    img.src = url; img.hidden = false; st.hidden = true;
    if(antigo && antigo.startsWith('blob:')) setTimeout(() => URL.revokeObjectURL(antigo), 2000);
  }catch(e){ img.hidden = true; st.hidden = false; st.textContent = 'o painel n\u00e3o respondeu'; }
}
(async function telas(){
  while(true){
    if(!document.hidden) await Promise.all(['worker1','worker2','xlm'].map(atualizaTela));
    await sleep(rodando || animando ? 600 : 1500);
  }
})();
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif self.path == "/api/casos":
            self._send(200, json.dumps({"casos": lista_casos(), "teste": bool(FAKE)}))
        elif self.path == "/api/vms":
            self._send(200, json.dumps(status_todas()))
        elif self.path.split("?")[0].startswith("/api/tela/"):
            nome = self.path.split("?")[0].rsplit("/", 1)[-1]
            if nome not in LOCK_TELA:
                self._send(404, json.dumps({"erro": "VM desconhecida"}))
                return
            try:
                self._send(200, tela(nome), "image/png")
            except FileNotFoundError:
                self._send(503, json.dumps({"erro": "VM desligada (sem o monitor /tmp/%s.mon)" % nome}))
            except PermissionError:
                self._send(503, json.dumps({"erro": "sem acesso ao monitor da VM: feche e abra o PAINEL.bat de novo"}))
            except Exception as e:
                self._send(503, json.dumps({"erro": "%s: %s" % (type(e).__name__, e)}))
        elif self.path == "/api/diag":
            self._send(200, json.dumps(diagnostico(), indent=1))
        else:
            self._send(404, json.dumps({"erro": "não encontrado"}))

    def do_POST(self):
        if self.path != "/api/rodar":
            self._send(404, json.dumps({"erro": "não encontrado"}))
            return
        try:
            n = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}").get("caso", "")
        except Exception:
            n = ""
        if n not in CASOS_INFO:
            self._send(400, json.dumps({"erro": "caso inválido"}))
            return
        with LOCK:
            try:
                r = roda_caso(n)
            except Exception as e:
                r = {"erro": "%s: %s" % (type(e).__name__, e)}
        self._send(200, json.dumps(r))


if __name__ == "__main__":
    print("Painel do laboratório em http://localhost:%d  (casos de %s)" % (PORT, CASOS))
    print("Deixe esta janela aberta enquanto usa o painel.")
    ThreadingHTTPServer((os.environ.get("PAINEL_BIND", "0.0.0.0"), PORT), H).serve_forever()
