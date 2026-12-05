#!/usr/bin/env python3
"""Gera a tabela FICTICIA de atividades em espaco confinado: dados/atividades.csv.

Uso: python3 ferramentas/gera_atividades.py      (sempre a mesma tabela: semente fixa)

Com 2000 atividades, a ordem das etapas de efeito grande (gases, bloqueio) sai igual com qualquer
semente; a das de efeito pequeno (epi, nr33, resgate) pode trocar de lugar com o acaso do sorteio.

Nao e dado real de nenhuma empresa. Cada linha e uma atividade com PET:
  epi, nr33, gases, vigia, bloqueio, resgate   1 = a etapa foi cumprida, 0 = falhou
  acidente                                     1 = houve acidente ou mal-estar na atividade
  grave                                        1 = o acidente foi grave (afastamento, hospital)

Os efeitos abaixo foram plantados de proposito, para o 07_analise_etapas.mnd ter o que encontrar:
cada etapa que falha soma uma chance de acidente, e a falta de resgate e de vigia pesa mais na
gravidade do que na chance de acontecer. Equipes que falham numa etapa tendem a falhar em outra
(o fator "equipe descuidada"), como costuma acontecer na pratica. Com dados reais, os numeros
seriam outros; o programa de analise e o mesmo.
"""
import os
import random

ETAPAS = ['epi', 'nr33', 'gases', 'vigia', 'bloqueio', 'resgate']
CUMPRE = {'epi': .90, 'nr33': .92, 'gases': .88, 'vigia': .89, 'bloqueio': .91, 'resgate': .87}
CHANCE = {'epi': .06, 'nr33': .04, 'gases': .22, 'vigia': .08, 'bloqueio': .16, 'resgate': .03}
GRAVIDADE = {'resgate': .45, 'vigia': .20}
BASE_ACIDENTE, BASE_GRAVE = .01, .15
N = 2000

if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    rnd = random.Random(4)
    os.makedirs('dados', exist_ok=True)
    with open('dados/atividades.csv', 'w') as f:
        f.write(','.join(ETAPAS + ['acidente', 'grave']) + '\n')
        for _ in range(N):
            descuido = .22 if rnd.random() < .15 else 0       # equipe descuidada: falha mais em tudo
            ok = {e: int(rnd.random() < CUMPRE[e] - descuido) for e in ETAPAS}
            p = BASE_ACIDENTE + sum(CHANCE[e] for e in ETAPAS if not ok[e])
            acidente = int(rnd.random() < min(p, .9))
            g = BASE_GRAVE + sum(GRAVIDADE.get(e, 0) for e in ETAPAS if not ok[e])
            sorteio = rnd.random()                                # sorteado sempre, para a sequencia nao depender do acidente
            grave = int(acidente and sorteio < min(g, .95))
            f.write(','.join(str(ok[e]) for e in ETAPAS) + ',%d,%d\n' % (acidente, grave))
    print('dados/atividades.csv:', N, 'atividades')
