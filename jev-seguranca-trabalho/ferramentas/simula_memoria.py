#!/usr/bin/env python3
"""Refaz, em Python e sem o worker, a memoria do 01_lookup.mnd sobre o corpus, para conferir o corpus
antes de rodar a avaliacao de verdade: quantos relatos a memoria trataria como "conhecidos" em cada
passada (na fria tem que ser zero) e quanto o juiz acerta, supondo um professor (XLM-R) que nunca erra.

Uso: simula_memoria.py sentencepiece.bpe.model [limite_conhecido=0.85]
Recursos do texto: pares (peca, proxima) em 2048 baldes e pecas isoladas em outros 2048, como no .mnd;
juiz com contagens normalizadas por resposta e a politica "medium" (auto 750, verify 550, sharpen 2).
A memoria aprende cada relato logo depois de responder, como no 05_eval.sh em modo treino.
"""
import os
import sys
from collections import defaultdict

import numpy as np
import sentencepiece as spm

sp = spm.SentencePieceProcessor(model_file=sys.argv[1])
LIMITE = float(sys.argv[2]) if len(sys.argv) > 2 else 0.85
PERGUNTAS = {'risco': (1, ['baixo', 'medio', 'alto']),
             'etapa': (2, ['epi', 'nr33', 'gases', 'vigia', 'bloqueio', 'resgate', 'nenhuma'])}
T_AUTO, T_VERIFY, SHARPEN = 750, 550, 2
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ids(texto):   # ids do Hugging Face (fairseq): <s>=0, </s>=2, pecas com deslocamento 1; ate 64
    return ([0] + [i + 1 for i in sp.encode(texto)] + [2])[:64]


def recursos(texto):
    t = ids(texto)
    b = np.zeros(4096)
    for a, c in zip(t, t[1:] + [0]):
        if c > 1:
            b[(a * 4099 + c) % 2048] += 1
    for a in t:
        if a > 2:
            b[(a * 4099) % 2048 + 2048] += 1
    return b


def corpus(nome):
    return [l.rstrip('\n').split('\t') for l in open(f'corpus/{nome}.tsv', encoding='utf-8') if l.strip()]


contagens = {r: np.zeros(4096) for _, rot in PERGUNTAS.values() for r in rot}
res = defaultdict(lambda: defaultdict(int))
for passada, linhas in [('fria', corpus('messages')), ('morna', corpus('messages')),
                        ('variantes', corpus('variants')), ('ineditos', corpus('unseen'))]:
    for linha in linhas:
        texto = linha[3]
        b = recursos(texto)
        q = b.sum()
        for pergunta, (col, rot) in PERGUNTAS.items():
            certo = linha[col]
            C = np.stack([contagens[r] for r in rot], 1)
            cob = (b[:, None] * (C > 0)).sum(0)
            k = int(np.argmax(cob * 1e5 + b @ C))
            segunda = np.sort(cob)[::-1][1]
            conhecido = cob[k] >= LIMITE * q and (cob[k] - segunda) * 10 >= 2 * q and q >= 3
            coberto = cob[k] * 10 >= q * 7 and q >= 3
            n = C.sum(0)
            with np.errstate(divide='ignore', invalid='ignore'):
                R = np.where(n > 0, np.minimum(C, 20000) * 1e5 / n, 0)
                soma = R.sum(1, keepdims=True)
                R = np.where(soma > 0, R * 1000 / soma, 1000 / len(rot))
            p = b @ R
            p = p * 1000 / p.sum()
            for _ in range(SHARPEN):
                p = p * p
                p = p * 1000 / p.sum()
            melhor = int(np.argmax(p))
            r = res[(pergunta, passada)]
            r['n'] += 1
            r['conhecidos'] += int(conhecido)
            if conhecido and rot[k] != certo:
                r['conhecidos_errados'] += 1
            if not conhecido and p[melhor] >= T_AUTO and coberto:
                r['auto'] += 1
                r['auto_certos'] += int(rot[melhor] == certo)
            r['juiz_certos'] += int(rot[melhor] == certo)
            if conhecido and passada in ('fria', 'ineditos'):
                print(f'conhecido na passada {passada} ({pergunta}): {texto}')
            contagens[certo] += b

for pergunta in PERGUNTAS:
    print(f'== {pergunta}')
    for passada in ('fria', 'morna', 'variantes', 'ineditos'):
        r = res[(pergunta, passada)]
        print(f'  {passada:<10} n {r["n"]:>4}  conhecidos {r["conhecidos"]:>4}  auto {r["auto"]:>3} '
              f'(certos {r["auto_certos"]})  juiz certo {r["juiz_certos"]:>4}')
