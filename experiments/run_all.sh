#!/usr/bin/env bash
# Run all 5,562 simulations, or pass --dry-run to preview the grid.
# JOBS=4 experiments/run_all.sh, or experiments/run_all.sh --jobs 4
set -euo pipefail
cd "$(dirname "$0")/.."
exec node experiments/run_all.mjs "$@"
