#!/usr/bin/env bash
# All simulations of the article and of Online Resource 1, written to results/raw/.
# Runs that already exist are skipped. About 6,200 runs and 5 GB.
#
# Usage: experiments/run_all.sh            (all processors)
#        JOBS=4 experiments/run_all.sh
set -euo pipefail
cd "$(dirname "$0")/.."
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN)}
MAIN=($(for i in $(seq 0 99); do echo $((40009 + 97 * i)); done))   # 100 seeds of the main experiment
SMALL=($(seq 801 820))                                               # 20 seeds of the complementary ones
REACH=(1 2 3 5 7 10 20)

runs() {
  for s in "${MAIN[@]}"; do for q in yes no; do
    for r in "${REACH[@]}"; do
      echo "$r $q $s main"
      echo "$r $q $s neutral --catalog neutral"
      echo "$r $q $s still --movement no"
    done
    echo "1 $q $s everyone --listeners all"
  done; done
  for s in "${SMALL[@]}"; do for q in yes no; do
    for r in 1 20; do
      for b in 5 10 20 40; do echo "$r $q $s gradual --beta $b"; done
      echo "$r $q $s long --rounds 10000 --snapshots 0,100,500,1000,3000,5000,7500,10000"
    done
    for r in "${REACH[@]}"; do for l in 10 40; do echo "$r $q $s listeners --listeners $l"; done; done
  done; done
  # First rounds with every listener, for the share of weak agreement (Section 4.3).
  for s in "${MAIN[@]}"; do for q in yes no; do echo "20 $q $s early --rounds 251 --snapshots 0,250 --detail 50,100"; done; done
  # The community followed in the examples (Figs. 1, 2, and 6).
  echo "20 yes 40203 narrative --detail 0 --person 218 --first 200"
  echo "20 no 40203 narrative --person 218"
}

# One line per run: reach, counterpoint, seed, folder, extra options.
run_one() {
  read -r r q s folder extra <<< "$1"
  # shellcheck disable=SC2086
  node model/simulate.mjs --reach "$r" --reply "$q" --seed "$s" --out "results/raw/$folder" --skip-existing yes $extra
}
export -f run_one
runs | tr '\n' '\0' | xargs -0 -P "$JOBS" -I{} bash -c 'run_one "$@"' _ {}
