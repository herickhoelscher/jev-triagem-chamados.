#!/bin/sh
# ============================================================================
# 05_eval.sh -- cold, warm, variants and unseen passes, for the two questions; every number, and every check, computed in maned
# ----------------------------------------------------------------------------
# usage: ./05_eval.sh            (~12 min: 336 relatos x 2 perguntas = 672 pedidos, cada um com o XLM)
#
# needs: the worker (. ~/.config/maned/xlm.env)
# does:  EMPTIES the memory, then sends every activity report (corpus/*.tsv: idioma, risco,
#        etapa, texto) through 04_query.sh's `decide` TWICE, one per question, in training
#        mode (S1_XLM=always, risk medium, policy.csv):
#          risco   baixo | medio | alto
#          etapa   epi | nr33 | gases | vigia | bloqueio | resgate | nenhuma
#        Both questions share one memory: each question's answers are their own label
#        columns, and lookup only looks at the candidate columns of the question asked.
#          pass 0 cold      126 relatos                        - the memory fills, the XLM decides
#          pass 1 warm      the same 126                       - known texts: the memory answers
#          pass 2 variants  42 near-duplicates                 - punctuation, a first word, a trailing sentence
#          pass 3 unseen    42 new reports, never recorded     - the judge alone, the honest number
#        One row per request (indices and ms) goes to work/eval/rows_<pergunta>.csv;
#        05_eval.mnd computes every metric and the four PASS checks from each, and
#        its printed log is the report (work/05_eval_<pergunta>.log).
# ============================================================================
S1_LIB=1 . "$(dirname "$0")/04_query.sh"
mkdir -p work/eval
passname() { case $1 in 0) echo cold ;; 1) echo warm ;; 2) echo variants ;; *) echo unseen ;; esac; }
langidx() { case $1 in en) echo 0 ;; pt) echo 1 ;; *) echo 2 ;; esac; }

echo "== four passes, two questions (the memory is emptied first) =="
rm -f work/memory.dqt work/memory.tsv work/labels.tsv work/descs.tsv work/labels_u.csv work/review.tsv work/decisions.tsv work/pending.tsv
run_mnd 00_init_memory.mnd
risco="baixo medio alto"
etapa="epi nr33 gases vigia bloqueio resgate nenhuma"
for l in $risco $etapa; do col_of "$l" > /dev/null; done   # columns 0..2 the risk, 3..9 the step
: > work/eval/rows_risco.csv
: > work/eval/rows_etapa.csv
t_start=$(ms)
pass=0
for src in messages messages variants unseen; do
  echo "== pass $pass $(passname "$pass"): $(grep -c . "corpus/$src.tsv") relatos =="
  while IFS="$TAB" read -r lang v_risco v_etapa text; do
    [ -n "$text" ] || continue
    prep "$text"
    for perg in risco etapa; do                 # (not $q: lookup sets q, the feature count)
      if [ "$perg" = risco ]; then labels=$risco; truth=$v_risco; else labels=$etapa; truth=$v_etapa; fi
      S1_XLM=always decide 1 $labels
      printf '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n' \
        "$pass" "$(langidx "$lang")" "$(col_of "$truth")" "$xlm_col" "$(col_of "$answer")" "$how" \
        "$best" "$p_best" "$tier" "$known" "$p_xlm" "$disputed" "$t_answer" "$t_xlm" "$t_lookup" >> "work/eval/rows_$perg.csv"
      printf '  %-5s %-8s -> %-8s via %-16s (xlm %-8s %s%%o, tier %s) %4d ms%s\n' "$perg" "$truth" "$answer" "$via" "$xlm_name" "$p_best" "$tier" "$t_answer" \
        "$([ "$disputed" = 1 ] && echo '  DISPUTED' || echo '')"
    done
  done < "corpus/$src.tsv"
  pass=$((pass + 1))
done
echo "$(( $(grep -c . work/eval/rows_risco.csv) + $(grep -c . work/eval/rows_etapa.csv) )) requests in $(( ($(ms) - t_start) / 1000 )) s -> work/eval/rows_risco.csv, rows_etapa.csv"
todas=""
for perg in risco etapa; do
  echo
  echo "== 05_eval.mnd, pergunta $perg (columns: cold, warm, variants, unseen) =="
  cp "work/eval/rows_$perg.csv" work/eval/rows.csv
  "$MANED_RUN" 05_eval.mnd | tee "work/05_eval_$perg.log"
  checks=$(sed -n 's/^checks : \[[^]]*\] = \[\(.*\)\]$/\1/p' "work/05_eval_$perg.log" | tr -d ',')
  echo "checks $perg: cold-never-known, warm->=95%-by-memory, warm-as-right-as-xlm, unseen-auto->=xlm = $checks (1 = PASS)"
  todas="$todas $checks"
done
case $todas in *0*) exit 1 ;; esac
