#!/usr/bin/env bash
# Phase 7X: does the Maxwell patch change results? test-backend-ops compares each CUDA op with the CPU.
# One run per weight type, so a crash in one type (stock llama.cpp has one on this card) does not
# hide the others. Same tests on the stock and the patched build.
set -uo pipefail
W=/srv/models/phase7x/correctness; mkdir -p $W
declare -A T=( [stock]=$HOME/src/llama.cpp/build-cuda/bin/test-backend-ops
               [maxwell]=$HOME/src/llama.cpp-maxwell/build-cuda-maxwell/bin/test-backend-ops )
TYPES="f16 q4_0 q4_1 q5_0 q8_0 q2_K q3_K q4_K q5_K q6_K iq2_xxs iq2_xs iq2_s iq3_xxs iq3_s iq4_nl iq4_xs"
printf '%-8s %-7s %-11s %6s %5s %s\n' type op build ok fail exit
for t in $TYPES; do for op in MUL_MAT MUL_MAT_ID; do for b in stock maxwell; do
  o=$W/$b-$op-$t.log
  [ -s $o ] || { timeout 1800 ${T[$b]} test -o $op -b CUDA0 -p "type_a=$t," > $o 2>&1; echo "exit=$?" >> $o; }
  printf '%-8s %-11s %-7s %6s %5s %s\n' $t $op $b "$(grep -c 'OK' $o)" "$(grep -c 'FAIL' $o)" "$(grep -o 'exit=[0-9]*' $o)"
done; done; done
