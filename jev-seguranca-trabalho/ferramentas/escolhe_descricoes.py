#!/usr/bin/env python3
"""Escolhe as descricoes das respostas pelo acerto do XLM-R, a partir dos vetores medidos no PC.

Uso: escolhe_descricoes.py PASTA_VETORES [SAIDA_labels.tsv]
A pasta tem textos.tsv (fonte, risco, etapa, texto), textos_u.csv, candidatas.tsv (resposta, descricao)
e candidatas_u.csv, gerados pelo JEV_VETORES.bat. A regra e a do 02_xlm_classify.mnd: a resposta do
relato e a da descricao de maior cosseno, entre as respostas da pergunta. A selecao usa so os 126
relatos de treino (messages); variants e unseen ficam de fora para medir.
Depois mede o PROTOTIPO de cada resposta (a media dos vetores dos relatos de treino dela, o que o
02_label_prototype.mnd calcula para a descricao "@exemplos") junto com a melhor descricao escrita.
Com SAIDA, grava o corpus/labels.tsv: para cada resposta, a melhor descricao e a linha @exemplos.
"""
import sys
import numpy as np

PERGUNTAS = {'risco': (1, ['baixo', 'medio', 'alto']),
             'etapa': (2, ['epi', 'nr33', 'gases', 'vigia', 'bloqueio', 'resgate', 'nenhuma'])}
MAX_POR_RESPOSTA = 6

pasta = sys.argv[1]
textos = [l.rstrip('\n').split('\t') for l in open(f'{pasta}/textos.tsv', encoding='utf-8') if l.strip()]
cands = [l.rstrip('\n').split('\t') for l in open(f'{pasta}/candidatas.tsv', encoding='utf-8') if l.strip()]
T = np.loadtxt(f'{pasta}/textos_u.csv', delimiter=',', ndmin=2)
C = np.loadtxt(f'{pasta}/candidatas_u.csv', delimiter=',', ndmin=2)
assert len(T) == len(textos) and len(C) == len(cands), (len(T), len(textos), len(C), len(cands))
T /= np.linalg.norm(T, axis=1, keepdims=True)
C /= np.linalg.norm(C, axis=1, keepdims=True)
S = T @ C.T                                    # cossenos [textos, candidatas]
fonte = np.array([t[0] for t in textos])
escolhidas = []

for pergunta, (coluna, rot) in PERGUNTAS.items():
    print(f'==== pergunta {pergunta}: {", ".join(rot)}')
    idx_q = [i for i, c in enumerate(cands) if c[0] in rot]
    crot = {i: rot.index(cands[i][0]) for i in idx_q}
    verdade = np.array([rot.index(t[coluna]) for t in textos])

    def prever(sel):
        sel = sorted(sel)
        return np.array([crot[i] for i in sel])[np.argmax(S[:, sel], axis=1)]

    def acerto(sel, f):
        m = fonte == f
        return (prever(sel)[m] == verdade[m]).mean()

    def relatorio(nome, sel):
        print(f'{nome:<28} treino {acerto(sel, "messages"):6.1%}  variantes {acerto(sel, "variants"):6.1%}  '
              f'ineditos {acerto(sel, "unseen"):6.1%}  ({len(sel)} descricoes)')

    primeiras = [i for i in idx_q if [j for j in idx_q if crot[j] == crot[i]].index(i) < 3]
    relatorio('as 3 primeiras de cada', primeiras)
    relatorio('todas as candidatas', idx_q)

    # selecao gulosa: comeca com a melhor de cada resposta e acrescenta a que mais ajuda no treino
    treino = fonte == 'messages'
    sel = []
    for r in range(len(rot)):
        idx = [i for i in idx_q if crot[i] == r]
        sel.append(max(idx, key=lambda i: S[treino & (verdade == r), i].mean()))
    while True:
        base = acerto(sel, 'messages')
        melhor, ganho = None, 0
        for i in idx_q:
            if i in sel or sum(crot[j] == crot[i] for j in sel) >= MAX_POR_RESPOSTA:
                continue
            g = acerto(sel + [i], 'messages') - base
            if g > ganho + 1e-9:
                melhor, ganho = i, g
        if melhor is None:
            break
        sel.append(melhor)
    relatorio('selecao gulosa', sel)
    for r in rot:
        print(' ', r)
        for i in sel:
            if cands[i][0] == r:
                print('    ', cands[i][1])
    # o prototipo de cada resposta mais a melhor descricao escrita dela (a primeira da selecao)
    primeira = {r: next(i for i in sel if crot[i] == r) for r in range(len(rot))}
    linhas, rot_linha = [], []
    for r in range(len(rot)):
        v = T[treino & (verdade == r)].mean(axis=0)
        linhas += [v / np.linalg.norm(v), C[primeira[r]]]
        rot_linha += [r, r]
    Rp, rot_linha = np.array(linhas), np.array(rot_linha)
    p = rot_linha[np.argmax(T @ Rp.T, axis=1)]
    print(f'{"prototipo + 1 descricao":<28} treino {(p == verdade)[fonte == "messages"].mean():6.1%}  '
          f'variantes {(p == verdade)[fonte == "variants"].mean():6.1%}  ineditos {(p == verdade)[fonte == "unseen"].mean():6.1%}'
          '  (o treino entra na media: so os ineditos medem de verdade)')
    for r in range(len(rot)):
        escolhidas.append((rot[r], cands[primeira[r]][1]))
    m = fonte == 'unseen'
    print('  confusao nos ineditos, prototipo (linha = verdade, coluna = resposta):', rot)
    for a in range(len(rot)):
        print(f'  {rot[a]:<10}', [int(((verdade == a) & (p == b) & m).sum()) for b in range(len(rot))])
    print()

if len(sys.argv) > 2:
    with open(sys.argv[2], 'w', encoding='utf-8') as f:
        for nome, desc in escolhidas:            # as respostas na ordem das perguntas
            f.write('%s\t%s\n%s\t@exemplos\n' % (nome, desc, nome))
    print('gravado', sys.argv[2])
