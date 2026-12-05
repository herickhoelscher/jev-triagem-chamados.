#!/usr/bin/env python3
"""Jev - interface web da PET em espaco confinado (adaptada do test_ui.py do System One).

    . ~/.config/maned/xlm.env         # o endereco e o login do worker
    python3 test_ui.py                # -> http://127.0.0.1:8808

Tres abas:
  Classificar relato   as duas perguntas da PET (nivel de risco e etapa que falhou) sobre um
                       relato, ou uma delas, ou uma pergunta livre. Usa o MESMO decide() do
                       tutorial (consumers/python/decide.py): a via rapida roda no processo pelo
                       manedpy; a via lenta (XLM-R) e o aprendizado sao maned-run no worker.
  Analise das etapas   roda o 07_analise_etapas.mnd sobre dados/atividades.csv e mostra qual
                       etapa mais evita acidente, a gravidade e a tabela de risco.
  API                  os enderecos desta interface e os do worker, com exemplos em curl.

Sem dependencias de terceiros alem do manedpy. Os dados do corpus e da analise sao ficticios.
"""
import json
import os
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "consumers", "python"))

# Importing decide chdirs to the project and loads 01_lookup.mnd once.
import decide as engine  # noqa: E402

engine.load_env()  # ~/.config/maned/xlm.env -> XLM_USER / XLM_PASS / S1_WORKER_HOST

# ensure a memory exists (no worker needed for this)
if not os.path.exists("work/memory.dqt"):
    os.makedirs("work/q/out", exist_ok=True)
    os.makedirs("work/ranges", exist_ok=True)
    engine.run_mnd("00_init_memory.mnd")

LOCK = threading.Lock()  # decide() shares work/q files + reloads the lookup; serialize

PORT = int(os.environ.get("S1_UI_PORT", "8808"))
WORKER_PORT = 4780  # the XLM worker's HTTP API
ETAPAS = ["epi", "nr33", "gases", "vigia", "bloqueio", "resgate"]   # a ordem das colunas do 07_analise_etapas.mnd


def worker_host():
    return os.environ.get("S1_WORKER_HOST", "")


def effective_learn():
    return int(os.environ.get("S1_LEARN", engine.DEFAULT_LEARN))


def config():
    """as respostas de cada pergunta da PET e a primeira descricao de cada uma (corpus/labels.tsv)"""
    return {"perguntas": {q: [[n, d] for n, d in engine.descricoes(q).items()] for q in engine.PERGUNTAS}}


def memoria():
    """quantas respostas a memoria ja aprendeu, por pergunta (work/memory.tsv), e quantas estao em espera"""
    de = {n: q for q, nomes in engine.PERGUNTAS.items() for n in nomes}
    por = {}
    for linha in engine.lines("work/memory.tsv"):
        nome = linha.split("\t", 1)[0]
        if nome:
            k = de.get(nome, "outras")
            por[k] = por.get(k, 0) + 1
    return {"total": sum(por.values()), "por_pergunta": por,
            "em_espera": len(engine.lines("work/pending.tsv")), "revisao": len(engine.lines("work/review.tsv"))}


def analise():
    """roda o 07_analise_etapas.mnd; devolve os valores de cada saida (inteiros, permil onde e taxa)"""
    t0 = time.time()
    v = engine.run_mnd("07_analise_etapas.mnd")
    return {"etapas": ETAPAS, "v": v, "ms": int((time.time() - t0) * 1000)}


def worker_status():
    """GET the worker's /api/status (no auth). Returns parsed JSON or {error}."""
    host = worker_host()
    if not host:
        return {"error": "S1_WORKER_HOST nao configurado (~/.config/maned/xlm.env)"}
    url = "http://%s:%d/api/status" % (host, WORKER_PORT)
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e), "url": url}


PAGE = r"""<!doctype html>
<html lang="pt-BR"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jev · PET em espaço confinado</title>
<style>
  :root{
    --bg:#f6f7f9; --card:#fff; --ink:#1a1c20; --muted:#6b7280; --line:#e4e7ec;
    --accent:#2563eb; --auto:#15803d; --verify:#b45309; --review:#b91c1c;
    --bar:#dbe3f0; --barfill:#2563eb; --code:#f0f2f6; --codeink:#1a1c20;
    --ok:#15803d; --tag:#eef2ff; --tagink:#3730a3;
  }
  @media (prefers-color-scheme:dark){:root:not([data-theme=light]){
    --bg:#0f1115; --card:#181b20; --ink:#e7e9ee; --muted:#9aa2af; --line:#2a2f37;
    --accent:#60a5fa; --auto:#4ade80; --verify:#fbbf24; --review:#f87171;
    --bar:#242a33; --barfill:#60a5fa; --code:#11141a; --codeink:#cfd6e0;
    --ok:#4ade80; --tag:#1e2436; --tagink:#a5b4fc;
  }}
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
  .wrap{max-width:760px;margin:0 auto;padding:24px 16px 64px}
  h1{font-size:20px;margin:0 0 2px}
  h2{font-size:16px;margin:26px 0 10px}
  .sub{color:var(--muted);font-size:13px;margin-bottom:18px}
  .sub b{color:var(--ink);font-weight:600}
  .tabs{display:inline-flex;border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-bottom:18px}
  .tabs button{border:0;background:transparent;color:var(--ink);padding:9px 20px;font:inherit;font-weight:600;cursor:pointer}
  .tabs button[aria-selected=true]{background:var(--accent);color:#fff}
  .panel[hidden]{display:none}
  .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}
  label{display:block;font-size:12px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;margin:0 0 6px}
  textarea,input[type=text]{width:100%;padding:10px;border:1px solid var(--line);border-radius:8px;
    background:transparent;color:var(--ink);font:inherit}
  textarea{resize:vertical;min-height:70px}
  .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
  .row>div{flex:1;min-width:120px}
  .seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
  .seg button{border:0;background:transparent;color:var(--ink);padding:8px 12px;font:inherit;cursor:pointer}
  .seg button[aria-pressed=true]{background:var(--accent);color:#fff}
  .labels .lrow{display:flex;gap:8px;margin-bottom:8px}
  .labels .lrow input.name{flex:0 0 120px}
  .labels .lrow input.desc{flex:1}
  .labels .lrow button{flex:0 0 auto;border:1px solid var(--line);background:transparent;color:var(--muted);border-radius:8px;cursor:pointer;padding:0 12px}
  .addbtn{border:1px dashed var(--line);background:transparent;color:var(--accent);border-radius:8px;padding:8px 12px;cursor:pointer;font:inherit}
  .go{background:var(--accent);color:#fff;border:0;border-radius:8px;padding:12px 20px;font:inherit;font-weight:600;cursor:pointer}
  .go:disabled{opacity:.5;cursor:progress}
  .ghost{background:transparent;border:1px solid var(--line);color:var(--ink);border-radius:8px;padding:9px 16px;font:inherit;font-weight:600;cursor:pointer}
  .chk{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
  .chk input{width:auto}
  .answer{font-size:28px;font-weight:700;margin:2px 0 4px}
  .badge{display:inline-block;font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;color:#fff;text-transform:uppercase;letter-spacing:.04em}
  .b-auto{background:var(--auto)} .b-verify{background:var(--verify)} .b-review{background:var(--review)}
  .meta{color:var(--muted);font-size:13px;margin-top:8px}
  .meta b{color:var(--ink)}
  .lanes{margin-top:14px;border:1px solid var(--line);border-radius:8px;overflow:hidden}
  .lane{display:flex;align-items:center;gap:10px;padding:8px 12px;font-size:13px}
  .lane+.lane{border-top:1px solid var(--line)}
  .lane .who{flex:0 0 76px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.03em;font-size:11px}
  .lane .what{flex:1}
  .lane .ms{flex:0 0 auto;color:var(--muted);font-variant-numeric:tabular-nums}
  .bars{margin-top:14px}
  .bar{display:flex;align-items:center;gap:10px;margin:6px 0}
  .bar .bn{flex:0 0 150px;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .bar .bt{flex:1;height:18px;background:var(--bar);border-radius:6px;overflow:hidden}
  .bar .bf{height:100%;background:var(--barfill);border-radius:6px}
  .bar .bv{flex:0 0 52px;text-align:right;font-variant-numeric:tabular-nums;font-size:13px}
  .note{margin-top:12px;padding:10px;border-radius:8px;font-size:13px;font-weight:600}
  .note-review{background:color-mix(in srgb,var(--review) 15%,transparent);color:var(--review)}
  .note-hold{background:color-mix(in srgb,var(--verify) 16%,transparent);color:var(--verify)}
  .note-ok{background:color-mix(in srgb,var(--ok) 15%,transparent);color:var(--ok)}
  .err{color:var(--review);font-weight:600;white-space:pre-wrap}
  details{margin-top:12px}summary{cursor:pointer;color:var(--muted);font-size:13px}
  pre{overflow:auto;background:var(--code);color:var(--codeink);border:1px solid var(--line);border-radius:8px;padding:12px;font-size:12.5px;line-height:1.45;margin:8px 0}
  code{background:var(--code);border-radius:4px;padding:1px 5px;font-size:13px}
  .hint{color:var(--muted);font-size:12px;margin-top:4px}
  .ep{border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin-bottom:12px;background:var(--card)}
  .ep .sig{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:14px;font-weight:600}
  .ep .m{display:inline-block;font-size:11px;font-weight:700;padding:2px 7px;border-radius:5px;background:var(--tag);color:var(--tagink);margin-right:8px;letter-spacing:.03em}
  .ep p{color:var(--muted);font-size:13px;margin:8px 0 4px}
  table.fields{width:100%;border-collapse:collapse;margin:6px 0 2px;font-size:13px}
  table.fields td{padding:3px 8px 3px 0;vertical-align:top}
  table.fields td.k{font-family:ui-monospace,Menlo,monospace;color:var(--accent);white-space:nowrap}
  table.t{width:100%;border-collapse:collapse;font-size:13px;margin:6px 0 4px}
  table.t th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);font-weight:600;padding:6px 8px;border-bottom:1px solid var(--line)}
  table.t td{padding:7px 8px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
  table.t td.n{text-align:right} table.t th.n{text-align:right}
  table.t tr.top td{font-weight:700}
  .pos{display:inline-block;min-width:22px;text-align:center;border-radius:6px;padding:1px 6px;background:var(--tag);color:var(--tagink);font-weight:700}
  .chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
  .chips button{border:1px solid var(--line);background:transparent;color:var(--ink);border-radius:999px;padding:5px 12px;font:inherit;font-size:13px;cursor:pointer}
  .qtitle{font-size:12px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin-bottom:4px}
  .ficticio{font-size:12px;color:var(--muted);border:1px dashed var(--line);border-radius:8px;padding:8px 10px;margin-bottom:14px}
  .resumo{font-size:15px;margin:4px 0 10px}
  .resumo b{font-size:18px}
</style></head>
<body><div class="wrap">
  <h1>Jev · Segurança em espaço confinado (PET)</h1>
  <div class="sub">a memória responde primeiro · o worker XLM-R ensina · worker <b id="host">…</b> · memória: <b id="mem">…</b> · S1_LEARN=<b id="learn">…</b>‰</div>
  <div class="ficticio">Relatos e histórico de atividades <b>fictícios</b>, escritos para este trabalho. Não são dados de nenhuma empresa.</div>

  <div class="tabs" role="tablist">
    <button role="tab" data-tab="decide" aria-selected="true">Classificar relato</button>
    <button role="tab" data-tab="analise" aria-selected="false">Análise das etapas</button>
    <button role="tab" data-tab="api" aria-selected="false">API</button>
  </div>

  <!-- ===================== CLASSIFICAR ===================== -->
  <div class="panel" id="panel-decide" role="tabpanel">
  <div class="card">
    <label>Pergunta</label>
    <div class="seg" id="mode">
      <button data-m="pet" aria-pressed="true">As duas</button>
      <button data-m="risco" aria-pressed="false">Nível de risco</button>
      <button data-m="etapa" aria-pressed="false">Etapa que falhou</button>
      <button data-m="livre" aria-pressed="false">Livre</button>
    </div>

    <div style="margin-top:14px">
      <label>Relato da atividade</label>
      <textarea id="text"></textarea>
      <div class="chips" id="chips"></div>
    </div>

    <div style="margin-top:14px" id="labelsBox"></div>

    <div class="row" style="margin-top:16px">
      <div>
        <label>Exigência para a memória responder sozinha</label>
        <div class="seg" id="risk">
          <button data-r="low" aria-pressed="false">Baixa</button>
          <button data-r="medium" aria-pressed="true">Média</button>
          <button data-r="high" aria-pressed="false">Alta</button>
        </div>
      </div>
      <div style="flex:0 0 auto">
        <label>&nbsp;</label>
        <label class="chk"><input type="checkbox" id="train"> modo treino (o XLM-R sempre roda e ensina a memória)</label>
      </div>
    </div>

    <div style="margin-top:16px">
      <button class="go" id="go">Classificar</button>
    </div>
  </div>
  <div id="out"></div>
  </div>

  <!-- ===================== ANALISE ===================== -->
  <div class="panel" id="panel-analise" role="tabpanel" hidden>
    <div class="card">
      <p class="sub" style="margin:0 0 10px">O <code>07_analise_etapas.mnd</code> lê o histórico de atividades
        (<code>dados/atividades.csv</code>: cada etapa da PET cumprida ou não, se houve acidente e se foi grave) e
        compara a taxa de acidente das atividades em que cada etapa falhou com a das que a cumpriram.</p>
      <button class="go" id="rodar">Rodar a análise</button> <span class="hint" id="anaHint"></span>
    </div>
    <div id="ana"></div>
  </div>

  <!-- ===================== API ===================== -->
  <div class="panel" id="panel-api" role="tabpanel" hidden>
    <p class="sub">Tudo o que a interface faz também está disponível por HTTP. Os exemplos usam
      <code>http://127.0.0.1:<span class="uiport">PORT</span></code> para esta interface e
      <code>$S1_WORKER_HOST:4780</code> para o worker.</p>

    <h2>API desta interface</h2>
    <div class="ep">
      <div><span class="m">POST</span><span class="sig">/api/pet</span></div>
      <p>As duas perguntas sobre um relato: nível de risco e etapa que falhou.</p>
      <pre>curl -s http://127.0.0.1:<span class="uiport">PORT</span>/api/pet \
  -H 'Content-Type: application/json' \
  -d '{"text":"O vigia saiu do posto e o técnico passou mal na galeria.","risk":"medium","train":false}'
# {"risco": {decisão}, "etapa": {decisão}}</pre>
    </div>
    <div class="ep">
      <div><span class="m">POST</span><span class="sig">/api/decide</span></div>
      <p>Uma pergunta com as respostas que você escolher, pelo mesmo <code>decide()</code> do tutorial.</p>
      <table class="fields">
        <tr><td class="k">mode</td><td>"choice" | "yesno" | "score"</td></tr>
        <tr><td class="k">text</td><td>o relato</td></tr>
        <tr><td class="k">risk</td><td>"low" | "medium" | "high": a linha do policy.csv (exigência)</td></tr>
        <tr><td class="k">train</td><td>true = o XLM-R sempre roda e ensina a memória</td></tr>
        <tr><td class="k">labels</td><td>[{"name","desc"}, …]</td></tr>
      </table>
      <p>Resposta (o dicionário de <code>decide()</code>):</p>
      <table class="fields">
        <tr><td class="k">answer</td><td>a resposta escolhida</td></tr>
        <tr><td class="k">via</td><td>memory:known | memory:auto | memory:verified | xlm</td></tr>
        <tr><td class="k">tier</td><td>auto | verify | review</td></tr>
        <tr><td class="k">p</td><td>{resposta: permil} a distribuição do juiz da memória</td></tr>
        <tr><td class="k">best, p_best</td><td>a escolha da memória e a confiança dela (permil)</td></tr>
        <tr><td class="k">xlm</td><td>a resposta do worker, quando a via lenta rodou</td></tr>
        <tr><td class="k">recorded / held / disputed</td><td>aprendido, em espera (margem baixa) ou contestado</td></tr>
        <tr><td class="k">ms</td><td>tempo total; raw[9] = memória, raw[8] = XLM-R</td></tr>
      </table>
    </div>
    <div class="ep">
      <div><span class="m">GET</span><span class="sig">/api/analise</span></div>
      <p>Roda o <code>07_analise_etapas.mnd</code> e devolve os números por etapa e a tabela de risco.</p>
      <pre>curl -s http://127.0.0.1:<span class="uiport">PORT</span>/api/analise | python3 -m json.tool</pre>
    </div>
    <div class="ep">
      <div><span class="m">GET</span><span class="sig">/api/worker-status</span></div>
      <p>Repassa o <code>/api/status</code> do worker (sem login).</p>
      <div class="row" style="margin:6px 0">
        <button class="ghost" id="pingWorker" type="button">Testar worker</button>
        <span class="hint" id="pingHint"></span>
      </div>
      <pre id="workerOut" hidden></pre>
    </div>

    <h2>A API do worker XLM-R <span class="hint">(máquina Bark, porta 4780)</span></h2>
    <div class="ep">
      <div><span class="m">GET</span><span class="sig">/api/status</span></div>
      <pre>curl -s http://$S1_WORKER_HOST:4780/api/status | python3 -m json.tool</pre>
    </div>
    <div class="ep">
      <div><span class="m">POST</span><span class="sig">/api/auth</span> e <span class="sig">/api/embed</span></div>
      <p>O login devolve um token; o embed transforma até 512 ids de tokens em um vetor de 1024 inteiros
        (média do XLM-R-large). Os programas <code>02_*.mnd</code> chamam isso pelo bloco <code>device{}</code>.
        O login fica em <code>~/.config/maned/xlm.env</code> (permissão 600), nunca no repositório.</p>
    </div>
  </div>

</div>
<script>
const NOMES = {baixo:"baixo", medio:"médio", alto:"alto", epi:"EPI e foto", nr33:"curso NR-33",
  gases:"medição de gases", vigia:"vigia", bloqueio:"bloqueio de energia", resgate:"plano de resgate",
  nenhuma:"nenhuma (PET completa)", yes:"sim", no:"não"};
const TITULO = {risco:"Nível de risco", etapa:"Etapa da PET que falhou", livre:"Pergunta livre"};
const EXEMPLOS = [
  ["alto · gases", "Sem medição de gases, o técnico desceu na câmara subterrânea e passou mal com o cheiro forte."],
  ["médio · vigia", "O vigia foi atender o telefone e a galeria ficou sem acompanhamento por quinze minutos; ninguém se machucou."],
  ["baixo · bloqueio", "Faltava o cadeado no disjuntor; o eletricista bloqueou e etiquetou antes de a equipe entrar."],
  ["baixo · nenhuma", "Inspeção da caixa subterrânea com a PET completa: EPI com foto, gases medidos, vigia e resgate no local."],
];
let mode = "pet", CONF = {risco:[], etapa:[]};
let LIVRE = [["sim","A atividade precisa ser interrompida"],["nao","A atividade pode continuar"]];
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const nome = x => x==null ? "" : (NOMES[x]||x);
const esc = s => String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pct = v => (v/10).toFixed(1)+"%";

$$('.tabs button').forEach(b=>b.onclick=()=>{
  $$('.tabs button').forEach(x=>x.setAttribute('aria-selected', x===b));
  ["decide","analise","api"].forEach(t=>$('#panel-'+t).hidden = b.dataset.tab!==t);
});

function secao(q, rows, editavel){
  return `<div class="qsec" data-q="${q}" style="margin-bottom:12px">
    <label>${TITULO[q]}: respostas e descrições</label>
    <div class="labels">${rows.map(([n,d])=>`<div class="lrow">
      <input class="name" type="text" value="${esc(n)}" ${editavel?'':'readonly'}>
      <input class="desc" type="text" value="${esc(d)}">
      ${editavel?'<button type="button" class="rm">×</button>':''}</div>`).join("")}</div>
    ${editavel?'<button class="addbtn" type="button">+ adicionar resposta</button>':''}</div>`;
}
function renderLabels(){
  const box = $("#labelsBox");
  if(mode==="pet") box.innerHTML = `<details><summary>ver as respostas e as descrições que o XLM-R compara</summary>
      <div style="margin-top:10px">${secao("risco",CONF.risco,false)}${secao("etapa",CONF.etapa,false)}
      <div class="hint">Além da descrição, cada resposta tem um protótipo: a média dos vetores dos relatos de treino dela
        (<code>@exemplos</code> em corpus/labels.tsv, calculada pelo 02_label_prototype.mnd).</div></div></details>`;
  else if(mode==="livre") box.innerHTML = secao("livre",LIVRE,true);
  else box.innerHTML = secao(mode,CONF[mode],false);
  box.querySelectorAll(".rm").forEach(b=>b.onclick=()=>b.parentElement.remove());
  box.querySelectorAll(".addbtn").forEach(b=>b.onclick=()=>{
    const r=document.createElement("div"); r.className="lrow";
    r.innerHTML=`<input class="name" type="text" placeholder="resposta"><input class="desc" type="text" placeholder="descrição"><button type="button" class="rm">×</button>`;
    r.querySelector(".rm").onclick=()=>r.remove();
    b.previousElementSibling.appendChild(r);
  });
}
function labelsDe(q){
  const sec = document.querySelector(`.qsec[data-q="${q}"]`);
  if(!sec) return CONF[q].map(([name,desc])=>({name,desc}));
  return [...sec.querySelectorAll(".lrow")].map(r=>({name:r.querySelector(".name").value.trim(),
    desc:r.querySelector(".desc").value.trim()})).filter(l=>l.name);
}
$("#mode").querySelectorAll("button").forEach(b=>b.onclick=()=>{
  mode=b.dataset.m;
  $("#mode").querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed", x===b));
  renderLabels();
});
$("#risk").querySelectorAll("button").forEach(b=>b.onclick=()=>
  $("#risk").querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed", x===b)));
$("#chips").innerHTML = EXEMPLOS.map(([t],i)=>`<button type="button" data-i="${i}">exemplo ${t}</button>`).join("");
$$("#chips button").forEach(b=>b.onclick=()=>{ $("#text").value = EXEMPLOS[b.dataset.i][1]; });
$("#text").value = EXEMPLOS[0][1];

function tierClass(t){return t==="auto"?"b-auto":t==="verify"?"b-verify":"b-review";}
const VIA = {"memory:known":"memória (já conhecido)","memory:auto":"memória (juiz confiante)",
  "memory:verified":"memória confirmada pelo XLM-R","xlm":"XLM-R"};

function cartao(titulo, d){
  if(d.error) return `<div class="card"><div class="err">${esc(d.error)}</div></div>`;
  const raw = d.raw||[], tLookup = raw[9], tXlm = raw[8];
  const bars = Object.entries(d.p).map(([n,v])=>`
    <div class="bar"><div class="bn" title="${esc(nome(n))}">${esc(nome(n))}</div>
      <div class="bt"><div class="bf" style="width:${Math.min(100,v/10)}%"></div></div>
      <div class="bv">${pct(v)}</div></div>`).join("");
  const cov = d.known ? ` · já conhecido, cobertura ${d.coverage[0]}/${d.coverage[1]}` : "";
  let lanes = `<div class="lane"><div class="who">memória</div>
      <div class="what">juiz → <b>${esc(nome(d.best))}</b> com ${pct(d.p_best)}${cov}</div>
      <div class="ms">${tLookup!=null?tLookup+" ms":""}</div></div>`;
  if(d.xlm) lanes += `<div class="lane"><div class="who">worker</div>
      <div class="what">XLM-R → <b>${esc(nome(d.xlm))}</b></div>
      <div class="ms">${tXlm!=null?tXlm+" ms":""}</div></div>`;
  let note = "";
  if(d.disputed) note = `<div class="note note-review">CONTESTADO: o XLM-R contrariou uma memória confiante; ficou para revisão (work/review.tsv) e não foi aprendido.</div>`;
  else if(d.held!=null) note = `<div class="note note-hold">EM ESPERA: a margem do XLM-R (${d.held}‰) ficou abaixo do limite S1_LEARN; respondido, mas não aprendido (work/pending.tsv).</div>`;
  else if(d.recorded) note = `<div class="note note-ok">A memória aprendeu este relato como <b>${esc(nome(d.recorded))}</b>.</div>`;
  return `<div class="card">
    <div class="qtitle">${esc(titulo)}</div>
    <div class="answer">${esc(nome(d.answer))}</div>
    <span class="badge ${tierClass(d.tier)}">${d.tier}</span>
    <span class="meta">via ${esc(VIA[d.via]||d.via)} · ${d.ms} ms</span>
    <div class="lanes">${lanes}</div>
    <div class="bars">${bars}</div>
    ${note}
    <details><summary>resposta completa</summary><pre>${esc(JSON.stringify(d,null,2))}</pre></details>
  </div>`;
}

async function pergunta(q, body){
  const labels = labelsDe(q);
  const r = await fetch("/api/decide",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify(Object.assign({mode:"choice", labels}, body))});
  return r.json();
}
$("#go").onclick=async()=>{
  const body={ text:$("#text").value,
    risk:[...$("#risk").querySelectorAll("button")].find(b=>b.getAttribute("aria-pressed")==="true").dataset.r,
    train:$("#train").checked };
  const btn=$("#go"); btn.disabled=true; btn.textContent="Classificando…";
  const qs = mode==="pet" ? ["risco","etapa"] : [mode];
  let html = "";
  try{
    for(const q of qs){ html += cartao(TITULO[q], await pergunta(q, body)); $("#out").innerHTML = html; }
  }catch(e){ $("#out").innerHTML = html + cartao("", {error:String(e)}); }
  btn.disabled=false; btn.textContent="Classificar"; memoria();
};

// ---- análise das etapas
$("#rodar").onclick=async()=>{
  const btn=$("#rodar"); btn.disabled=true; $("#anaHint").textContent="rodando 07_analise_etapas.mnd…";
  try{
    const a = await (await fetch("/api/analise")).json();
    if(a.error){ $("#ana").innerHTML = `<div class="card"><div class="err">${esc(a.error)}</div></div>`; }
    else renderAnalise(a);
    $("#anaHint").textContent = a.error ? "" : a.ms+" ms";
  }catch(e){ $("#ana").innerHTML = `<div class="card"><div class="err">${esc(e)}</div></div>`; }
  btn.disabled=false;
};
function renderAnalise(a){
  const E = a.etapas, v = a.v, permil = x => (x/10).toFixed(1)+"%";
  const ordem = E.map((_,i)=>i).sort((i,j)=>v.pos[i]-v.pos[j]);
  const ordemG = E.map((_,i)=>i).sort((i,j)=>v.pos_grave[i]-v.pos_grave[j]);
  const vezes = (rr) => rr ? (rr/100).toFixed(1).replace(".",",")+"x" : "-";
  const top = E[ordem[0]], topG = E[ordemG[0]];
  const t1 = ordem.map(i=>`<tr class="${v.pos[i]===1?'top':''}"><td><span class="pos">${v.pos[i]}</span> ${esc(nome(E[i]))}</td>
    <td class="n">${v.sem[i]}</td><td class="n">${permil(v.taxa_sem[i])}</td><td class="n">${permil(v.taxa_com[i])}</td>
    <td class="n">+${permil(v.diferenca[i])}</td><td class="n">${vezes(v.risco_rel[i])}</td>
    <td class="n">${v.so_ela_n[i]} · ${permil(v.so_ela_taxa[i])}</td></tr>`).join("");
  const t2 = ordemG.map(i=>`<tr class="${v.pos_grave[i]===1?'top':''}"><td><span class="pos">${v.pos_grave[i]}</span> ${esc(nome(E[i]))}</td>
    <td class="n">${permil(v.grave_sem[i])}</td><td class="n">${permil(v.grave_com[i])}</td>
    <td class="n">${v.dif_grave[i]>=0?'+':''}${permil(v.dif_grave[i])}</td></tr>`).join("");
  const faixas = ["nenhuma","1","2","3 ou mais"];
  const t3 = faixas.map((f,i)=>`<tr><td>${f}</td><td class="n">${v.faltando_n[i]}</td>
    <td class="n">${permil(v.faltando_taxa[i])}</td><td class="n">${permil(v.faltando_grave[i])}</td></tr>`).join("");
  const rel = v.seguras_taxa[0] ? (v.inseguras_taxa[0]/v.seguras_taxa[0]).toFixed(1).replace(".",",") : "-";
  $("#ana").innerHTML = `
  <div class="card">
    <div class="qtitle">Resumo · ${v.n[0]} atividades, ${v.n_acidentes[0]} acidentes, ${v.n_graves[0]} graves</div>
    <div class="resumo">A etapa que mais evita acidente é <b>${esc(nome(top))}</b>; a que mais evita que o acidente seja grave é <b>${esc(nome(topG))}</b>.</div>
    <div class="meta">Atividades seguras (todas as etapas cumpridas): <b>${v.seguras_n[0]}</b>, com <b>${permil(v.seguras_taxa[0])}</b> de acidentes.
      Com alguma etapa falhando: <b>${v.inseguras_n[0]}</b>, com <b>${permil(v.inseguras_taxa[0])}</b> (${rel} vezes mais).</div>
  </div>
  <div class="card">
    <div class="qtitle">Acidente: com e sem cada etapa</div>
    <table class="t"><tr><th>Etapa</th><th class="n">Falhou em</th><th class="n">Acidentes sem</th><th class="n">Com</th>
      <th class="n">A mais</th><th class="n">Vezes</th><th class="n">Só ela falhou</th></tr>${t1}</table>
    <div class="hint">"Só ela falhou": atividades em que essa foi a única etapa que falhou, e a taxa de acidente nelas.
      Separa o efeito da etapa do de outras que costumam falhar junto.</div>
  </div>
  <div class="card">
    <div class="qtitle">Gravidade: dos acidentes, quantos foram graves</div>
    <table class="t"><tr><th>Etapa</th><th class="n">Graves sem</th><th class="n">Com</th><th class="n">Diferença</th></tr>${t2}</table>
  </div>
  <div class="card">
    <div class="qtitle">Tabela de risco: etapas que falharam na atividade</div>
    <table class="t"><tr><th>Etapas faltando</th><th class="n">Atividades</th><th class="n">Acidentes</th><th class="n">Acidentes graves</th></tr>${t3}</table>
  </div>`;
}

function memoria(){
  fetch("/api/memoria").then(r=>r.json()).then(j=>{
    const p = j.por_pergunta||{};
    const partes = [["risco","risco"],["etapa","etapa"],["outras","outras perguntas"]].filter(([k])=>p[k]).map(([k,t])=>t+" "+p[k]).join(", ");
    $("#mem").textContent = j.total+" respostas aprendidas"+(partes?" ("+partes+")":"")+(j.em_espera?" · "+j.em_espera+" em espera":"");
  }).catch(()=>{});
}
$("#pingWorker").onclick=async()=>{
  const btn=$("#pingWorker"), hint=$("#pingHint"), out=$("#workerOut");
  btn.disabled=true; hint.textContent="testando…";
  try{
    const j=await (await fetch("/api/worker-status")).json();
    out.hidden=false; out.textContent=JSON.stringify(j,null,2);
    hint.textContent = j.error ? "fora do ar" : (j.ready? "pronto · "+(j.engine_tier||"") : (j.status_line||"respondeu"));
  }catch(e){ out.hidden=false; out.textContent=String(e); hint.textContent="erro"; }
  btn.disabled=false;
};
fetch("/api/host").then(r=>r.json()).then(j=>{
  $("#host").textContent = j.host || "(sem worker)";
  $("#learn").textContent = j.learn;
  $$(".uiport").forEach(e=>e.textContent = j.port);
});
fetch("/api/config").then(r=>r.json()).then(j=>{ CONF = j.perguntas; renderLabels(); });
memoria();
</script>
</body></html>"""


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass

    def _seguro(self, fn):
        """roda fn() e responde o JSON; uma falha do maned-run (sys.exit) vira {error}"""
        try:
            with LOCK:
                d = fn()
            self._send(200, json.dumps(d))
        except SystemExit as e:
            self._send(200, json.dumps({"error": str(e.code)}))
        except Exception as e:
            self._send(200, json.dumps({"error": "%s: %s" % (type(e).__name__, e)}))

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/index"):
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif self.path == "/api/host":
            self._send(200, json.dumps({"host": worker_host() or "(unset)", "port": PORT, "learn": effective_learn()}))
        elif self.path == "/api/config":
            self._send(200, json.dumps(config()))
        elif self.path == "/api/worker-status":
            self._send(200, json.dumps(worker_status()))
        elif self.path == "/api/memoria":
            self._send(200, json.dumps(memoria()))
        elif self.path == "/api/analise":
            self._seguro(analise)
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path not in ("/api/decide", "/api/pet"):
            self._send(404, json.dumps({"error": "not found"}))
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n) or b"{}")
        except Exception as e:
            self._send(400, json.dumps({"error": "bad request: %s" % e}))
            return
        text = (req.get("text") or "").strip()
        risk = req.get("risk", "medium")
        train = bool(req.get("train"))
        if not text:
            self._send(400, json.dumps({"error": "need text"}))
            return
        if self.path == "/api/pet":
            self._seguro(lambda: engine.pet(text, risk=risk, train=train))
            return
        mode = req.get("mode", "choice")
        labels = {l["name"]: (l.get("desc") or l["name"]) for l in req.get("labels", []) if l.get("name")}
        if not labels:
            self._send(400, json.dumps({"error": "need at least one label"}))
            return
        ordinal = {n: int(n) for n in labels} if mode == "score" else None

        def uma():
            d = engine.decide(text, labels, risk=risk, ordinal=ordinal, train=train)
            d["mode"] = mode
            return d
        self._seguro(uma)


if __name__ == "__main__":
    host = worker_host() or "(unset)"
    bind = os.environ.get("S1_UI_BIND", "127.0.0.1")   # 0.0.0.0 no WSL, para o navegador do Windows alcancar
    print("Jev (PET em espaco confinado)  ->  http://localhost:%d" % PORT)
    print("worker: %s  (a via lenta precisa dele no ar)  ·  S1_LEARN=%d" % (host, effective_learn()))
    ThreadingHTTPServer((bind, PORT), H).serve_forever()
