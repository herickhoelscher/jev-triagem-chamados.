#!/usr/bin/env python3
"""Jev - seguranca em espaco confinado (PET, NR-33), adaptado do System One em Python do tutorial Maned.

A Python app that IS a System One: the memory lookup runs in-process through
the manedpy binding, the worker and the record are maned-run processes.

Caso de uso: cada relato de atividade em espaco confinado recebe duas respostas
(corpus/labels.tsv): o nivel de risco (baixo, medio, alto) e a etapa da PET que
falhou (epi, nr33, gases, vigia, bloqueio, resgate ou nenhuma). Sao duas perguntas
de escolha sobre o mesmo texto; o calculo continua todo nos programas .mnd e este
arquivo so liga os processos, como no original. Os relatos do corpus sao ficticios.

    python3 consumers/python/decide.py "Sem medicao de gases, o tecnico desceu e passou mal." gases vigia bloqueio

    pip install manedpy                                   # 0.4.2 or newer
    python3 consumers/python/decide.py                    # um relato de exemplo, as duas perguntas
    python3 consumers/python/decide.py --pet "relato"     # as duas perguntas sobre um relato
    python3 consumers/python/decide.py [--risk low|medium|high] [--train] "text" label[=description]...
    python3 consumers/python/decide.py --yesno "text" "statement" ["negation"]
    python3 consumers/python/decide.py --score "text" 1="..." 2="..." 3="..."

What `decide` does per question, in order:
  1. lookup   01_lookup.mnd through manedpy, text bytes in, the decision's numbers out
  2. answer   at once when the text is known or the judge's tier is auto
  3. xlm      else maned-run 02_xlm_classify.mnd on the worker; tier verify is
              confirmed or overruled by it
  4. record   maned-run 03_record.mnd (it rewrites work/memory.dqt), then one
              line appended to work/memory.tsv; the script is reloaded
Training mode (train=True, --train): the XLM runs on every request and its
label is learned even when the memory answered alone, and the verifier holds
back a label a confident, informed memory contradicts (work/review.tsv).
Strings, files and processes are the app's; every number is a program's.
"""
import os
import re
import subprocess
import sys
import time

from manedpy import maned as mnd

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(PROJECT)                      # every path in the .mnd files is relative to the project folder
MANED_RUN = os.environ.get("MANED_RUN", "maned-run")
TIERS = ["review", "verify", "auto"]
RISK = {"low": 0, "medium": 1, "high": 2}
DEFAULT_LEARN = 20                     # min teacher cosine margin to learn (permille); override with S1_LEARN. 20 for the PET prototypes: on the unseen reports it keeps ~72% of the answers, 83% right (risco) and 100% (etapa) (see README).


def load_env():
    """the worker's address and login from ~/.config/maned/xlm.env, unless already in the environment (the device blocks read them with env())"""
    path = os.path.expanduser("~/.config/maned/xlm.env")
    if os.path.exists(path):
        for line in open(path):
            m = re.match(r"\s*(?:export\s+)?(\w+)=(.*)", line)
            if m:
                os.environ.setdefault(m.group(1), m.group(2).strip().strip('"'))


def run_mnd(name):
    """maned-run PROGRAM -> {output: [raw ints]} from the lines 'name : [shape] = [values]'"""
    r = subprocess.run([MANED_RUN, name], capture_output=True, text=True)
    if r.returncode:
        sys.exit("%s failed:\n%s%s" % (name, r.stdout, r.stderr))
    return {m.group(1): [int(v) for v in m.group(2).split(",")]
            for m in re.finditer(r"^(\w+) : \[[^\]]*\] = \[([^\]]*)\]", r.stdout, re.M)}


def lines(path):
    return [l.rstrip("\n") for l in open(path, encoding="utf-8")] if os.path.exists(path) else []


def col_of(name):
    """work/labels.tsv: line i is memory column i; a new name takes the next column"""
    names = lines("work/labels.tsv")
    if name not in names:
        names.append(name)
        open("work/labels.tsv", "a", encoding="utf-8").write(name + "\n")
    return names.index(name)


def describe(name, desc):
    """each (label, description) is embedded once on the worker: work/descs.tsv row i = work/labels_u.csv row i.
    The description "@exemplos" is the label's prototype: its training reports in corpus/messages.tsv
    are embedded 20 at a time and 02_label_prototype.mnd averages them into one unit row."""
    if "%s\t%s" % (name, desc) in lines("work/descs.tsv"):
        return
    if desc == "@exemplos":
        textos = [c[3] for c in (l.split("\t") for l in lines("corpus/messages.tsv")) if len(c) >= 4 and name in (c[1], c[2])]
        if not textos:
            sys.exit("no example in corpus/messages.tsv for %s" % name)
        vetores = ""
        for i in range(0, len(textos), 20):
            open("work/q/new_descs.txt", "w", encoding="utf-8").write("".join(t + "\n" for t in textos[i:i + 20]))
            run_mnd("02_label_embed.mnd")
            vetores += open("work/q/new_u.csv").read()
        open("work/q/proto_in.csv", "w").write(vetores)
        run_mnd("02_label_prototype.mnd")
    else:
        open("work/q/new_descs.txt", "w", encoding="utf-8").write(desc + "\n")
        run_mnd("02_label_embed.mnd")
    open("work/labels_u.csv", "a").write(open("work/q/new_u.csv").read())
    open("work/descs.tsv", "a", encoding="utf-8").write("%s\t%s\n" % (name, desc))


def corpus_descs(name):
    """the descriptions corpus/labels.tsv gives a label (its written ones and @exemplos), in order"""
    return [l.split("\t", 1)[1] for l in lines("corpus/labels.tsv") if l.startswith(name + "\t")]


def req_csv(names, risk, ordinal):
    """the [4,32] request: candidate columns, their ranks, the risk level"""
    cand, ordv = [0] * 32, [0] * 32
    for n in names:
        cand[col_of(n)] = 1
        ordv[col_of(n)] = ordinal.get(n, 0)
    rows = [cand, ordv, [risk] + [0] * 31, [0] * 32]
    return "".join(",".join(str(v) for v in r) + "\n" for r in rows)


def values(part):
    """an out:: csv part, decoded at quantres 3 ('0.955'), back to raw ints (955)"""
    return [int(round(float(x) * 1000)) for x in part.decode().strip().split(",")]


# the lookup opens work/q/text.txt and work/q/req.csv when it loads; decide() rewrites them on
# every call, so a fresh checkout only needs the two placeholders to exist
os.makedirs("work/q/out", exist_ok=True)
for _f, _blank in (("work/q/text.txt", "\n"), ("work/q/req.csv", ("0," * 31 + "0\n") * 4)):
    if not os.path.exists(_f):
        open(_f, "w").write(_blank)
lookup = mnd.load("01_lookup.mnd")


def decide(text, labels, risk="medium", ordinal=None, train=False):
    """labels: {name: description}; ordinal: {name: rank} for Score questions -> the typed decision"""
    global lookup
    text = " ".join(text.split())
    names = list(labels)
    os.makedirs("work/q", exist_ok=True)
    open("work/q/text.txt", "w", encoding="utf-8").write(text + "\n")   # for the maned-run lanes
    t0 = time.time()
    out = lookup.run_files(msg=text.encode(), req=req_csv(names, RISK[risk], ordinal or {}).encode())
    v = {k: values(b) for k, b in out.items()}
    t_lookup = int((time.time() - t0) * 1000)
    best, p_best, tier, known, kbest = v["best"][0], v["p_best"][0], v["tier"][0], v["known"][0], v["kbest"][0]
    p, label = v["p"], lines("work/labels.tsv")
    answer = via = xlm = None
    how, t_xlm, recorded, disputed, p_xlm, held = 3, 0, None, False, 0, None
    if known:
        answer, via, how = label[kbest], "memory:known", 0
    elif tier == 2:
        answer, via, how = label[best], "memory:auto", 1
    if answer is None or train:
        for n, d in labels.items():
            for extra in corpus_descs(n):    # the corpus descriptions and the prototype of a PET answer
                describe(n, extra)
            describe(n, d)
        descs = [l.split("\t", 1)[0] for l in lines("work/descs.tsv")]
        open("work/q/cand_d.csv", "w").write(",".join("0.001" if d in names else "0.000" for d in descs) + "\n")
        t1 = time.time()
        cls = run_mnd("02_xlm_classify.mnd")
        xcol = col_of(descs[cls["best"][0]])
        t_xlm = int((time.time() - t1) * 1000)
        xlm, p_xlm = label[xcol], p[xcol]
        # the teacher's confidence: the cosine margin between its best and second-best
        # candidate LABEL (max cosine over each label's descriptions). s is x10^6 raw.
        s = cls.get("s", [])
        bylabel = {}
        for i, dn in enumerate(descs):
            if dn in names and i < len(s):
                bylabel[dn] = max(bylabel.get(dn, -10 ** 9), s[i])
        topc = sorted(bylabel.values(), reverse=True)
        margin = (topc[0] - topc[1]) if len(topc) >= 2 else 10 ** 12
        learn = int(os.environ.get("S1_LEARN", DEFAULT_LEARN))
        confident = train or (tier == 1 and best == xcol) or margin >= learn * 1000  # training learns unconditionally; the gate is for normal, unprompted learning
        if answer is None:
            if tier == 1 and best == xcol:
                answer, via, how = label[best], "memory:verified", 2
            else:
                answer, via, how = xlm, "xlm", 3
        # the verifier: a confident, informed memory contradicted by a label it gives little weight
        disputed = bool(v["informed"][0]) and tier == 2 and best != xcol and p_xlm < v["t_dispute"][0]
        if disputed:
            open("work/review.tsv", "a", encoding="utf-8").write("%s\t%s\t%d\t%d\t%s\n" % (xlm, label[best], p_best, p_xlm, text))
        elif not (known and xlm == label[kbest]):
            if confident:
                open("work/q/label.csv", "w").write("%d\n" % xcol)
                run_mnd("03_record.mnd")                 # rewrites work/memory.dqt
                open("work/memory.tsv", "a", encoding="utf-8").write("%s\t%s\n" % (xlm, text))
                recorded = xlm
                lookup.close()
                lookup = mnd.load("01_lookup.mnd")      # the memory it loaded has changed on disk
            else:
                # the teacher was too unsure to learn from unprompted: hold it for review
                held = margin // 1000
                open("work/pending.tsv", "a", encoding="utf-8").write(
                    "%s\t%d\t%s\t%s\n" % (xlm, held, "|".join(names), text))
    t_answer = t_lookup + (t_xlm if how >= 2 else 0)
    return {"answer": answer, "via": via, "tier": TIERS[tier], "known": bool(known),
            "p": {n: p[col_of(n)] for n in names}, "expected": v["expected"][0] / 1000.0,
            "xlm": xlm, "recorded": recorded, "disputed": disputed, "held": held, "ms": t_answer,
            # the lookup's own numbers, for a transcript or an evaluation row
            "best": label[best], "p_best": p_best, "coverage": (v["cov_best"][0], v["q"][0]),
            "raw": [how, best, p_best, tier, known, p_xlm, int(disputed), t_answer, t_xlm, t_lookup]}


def transcript(d):
    """the decision as three lines, the way the tutorial reads them"""
    out = "memory  %-10s p %d%%o  tier %s  known %d" % (d["best"], d["p_best"], d["tier"], d["known"])
    if d["known"]:
        out += " (coverage %d/%d)" % d["coverage"]
    out += "   %d ms\n" % d["raw"][9]
    if d["xlm"]:
        out += "xlm     %-10s %d ms\n" % (d["xlm"], d["raw"][8])
    out += "ANSWER  %-10s via %s in %d ms" % (d["answer"], d["via"], d["ms"])
    if d["recorded"]:
        out += "  (recorded as %s)" % d["recorded"]
    if d["disputed"]:
        out += "  DISPUTED: held back for review, not learned"
    if d.get("held") is not None:
        out += "\nHELD    low teacher confidence (margin %d%%o) -> work/pending.tsv, not learned" % d["held"]
    return out


def show_pending():
    """print the answers held for review (work/pending.tsv): teacher label, margin, candidates, text"""
    rows = lines("work/pending.tsv")
    if not rows:
        print("nothing held for review")
        return
    print("teacher\tmargin\tcandidates\ttext")
    for r in rows:
        print(r)


def commit(name, text):
    """record one confirmed (text, label) into the memory, the way decide's record path does"""
    global lookup
    os.makedirs("work/q", exist_ok=True)
    open("work/q/text.txt", "w", encoding="utf-8").write(text + "\n")
    open("work/q/label.csv", "w").write("%d\n" % col_of(name))
    run_mnd("03_record.mnd")
    open("work/memory.tsv", "a", encoding="utf-8").write("%s\t%s\n" % (name, text))
    lookup.close()
    lookup = mnd.load("01_lookup.mnd")


def resolve(args):
    """learn the held answers. `--resolve` confirms each one; `--resolve accept` takes the
    teacher's label for every row without asking. A corrected label, or `s` to skip, is read
    from the keyboard; skipped rows stay in the queue."""
    accept_all = bool(args) and args[0] == "accept"
    rows = lines("work/pending.tsv")
    if not rows:
        print("nothing held for review")
        return
    kept = []
    for r in rows:
        f = r.split("\t")
        if len(f) < 4:
            continue
        teacher, margin, cands, text = f[0], f[1], f[2], f[3]
        name = teacher
        if not accept_all:
            try:
                ans = input("\n%s\n  candidates: %s\n  teacher: %s (margin %s%%o)\n  [Enter]=accept, a label, or s=skip: "
                            % (text, cands.replace("|", ", "), teacher, margin)).strip()
            except EOFError:
                ans = "s"
            if ans == "s":
                kept.append(r)
                continue
            if ans:
                name = ans
        commit(name, text)
        print("  learned: %s" % name)
    open("work/pending.tsv", "w", encoding="utf-8").write("".join(x + "\n" for x in kept))


def main(argv):
    """the command line: a Choice, yes/no or Score question, the review queue, or the demos"""
    load_env()
    if argv and argv[0] == "--pending":
        return show_pending()
    if argv and argv[0] == "--resolve":
        return resolve(argv[1:])
    if argv and argv[0] == "--pet":
        for q, d in pet(argv[1]).items():
            print("== " + q + "\n" + transcript(d))
        return
    risk, kind, train = "medium", "choice", False
    while argv and argv[0].startswith("--"):
        flag = argv.pop(0)
        if flag == "--risk":
            risk = argv.pop(0)
        elif flag == "--train":
            train = True
        elif flag in ("--yesno", "--score"):
            kind = flag[2:]
        else:
            sys.exit("unknown flag " + flag)
    if not argv:
        return demo()
    text, args = argv[0], argv[1:]
    if kind == "yesno":
        statement = args[0]
        negation = args[1] if len(args) > 1 else "It is not the case that " + statement[0].lower() + statement[1:]
        d = decide(text, {"yes": statement, "no": negation}, risk, train=train)
        print(transcript(d) + "\nP(yes)  %d%%o" % d["p"]["yes"])
    elif kind == "score":
        labels = dict(a.split("=", 1) for a in args)
        d = decide(text, labels, risk, ordinal={n: int(n) for n in labels}, train=train)
        print(transcript(d) + "\nexpected rank %.2f" % d["expected"])
    else:
        labels = {}
        for a in args:          # name, or name=description; a bare name uses the corpus descriptions, else itself
            name, _, desc = a.partition("=")
            corpus = corpus_descs(name)
            labels[name] = desc or (corpus[0] if corpus else name)
        print(transcript(decide(text, labels, risk, train=train)))


# as duas perguntas da PET: as respostas de cada uma, na ordem da memoria
PERGUNTAS = {
    "risco": ["baixo", "medio", "alto"],
    "etapa": ["epi", "nr33", "gases", "vigia", "bloqueio", "resgate", "nenhuma"],
}


def descricoes(pergunta):
    """{resposta: a primeira descricao dela em corpus/labels.tsv} para uma pergunta da PET"""
    primeira = {}
    for l in lines("corpus/labels.tsv"):
        nome, _, desc = l.partition("\t")
        if desc and desc != "@exemplos" and nome not in primeira:
            primeira[nome] = desc
    return {n: primeira.get(n, n) for n in PERGUNTAS[pergunta]}


def pet(text, risk="medium", train=False):
    """as duas perguntas sobre o mesmo relato: {risco: decisao, etapa: decisao}"""
    return {q: decide(text, descricoes(q), risk, train=train) for q in PERGUNTAS}


EXEMPLO = "Sem medição de gases, o técnico desceu na câmara subterrânea e passou mal com o cheiro forte."


def demo():
    """um relato de exemplo e as duas perguntas da PET"""
    print("relato: " + EXEMPLO)
    for q, d in pet(EXEMPLO).items():
        print("%-6s %s  (p %d‰, tier %s, via %s, %d ms)" % (q + ":", d["answer"], d["p"][d["answer"]], d["tier"], d["via"], d["ms"]))


if __name__ == "__main__":
    main(sys.argv[1:])
