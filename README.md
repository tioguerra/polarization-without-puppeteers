# Polarization without puppeteers

Code, data, and results of the article *Polarization without puppeteers: an agent-based model of counterpoint and
reach*, by Rodrigo da Silva Guerra (Universidade Federal do Rio Grande, ORCID
[0000-0003-4011-0901](https://orcid.org/0000-0003-4011-0901)).

## Contents

| Path | Content |
|---|---|
| `catalog/data/` | the 40 proposals, the 4,000 statements, the three scoring passes, and the score matrices |
| `catalog/` | scripts and rubrics that generated and scored the statements |
| `model/model.mjs` | the agent-based model |
| `model/simulate.mjs` | one simulation, with its options |
| `experiments/run_all.sh` | all simulations of the article and of Online Resource 1 |
| `experiments/run_all.mjs` | experiment grid and worker pool used by `run_all.sh` |
| `tests/` | reproducibility checks and timing comparisons with the original revision |
| `analysis/` | measures, numbers, tables, and figures |
| `results/` | measures of every run, data of the example community, numbers, tables, and figures |

## Requirements

Node.js 23, Python 3.12 with the packages of `requirements.txt`, and a LaTeX installation (the figures are typeset with
LaTeX). The simulator has no external dependencies.

```bash
pip install -r requirements.txt
```

## Reproducing the results

The numbers, tables, and figures follow from the measures stored in `results/`, in about a minute:

```bash
python3 analysis/make_numbers.py
```

```bash
python3 analysis/figures.py
```

To run the 5,562 simulations (about 5 GB of raw output in `results/raw/`) and then measure them:

```bash
experiments/run_all.sh
```

```bash
python3 analysis/measure.py
```

After that, run `make_numbers.py` and `figures.py` again.

The simulations are deterministic: a given seed and set of options produce the same trajectory.

A single run, for example the community with long reach followed in the examples of the article:

```bash
node model/simulate.mjs --reach 20 --seed 40203 --out results/raw/example
```

### Running and resuming batches

Both commands above use the same model. The batch command distributes independent simulations among persistent
workers. Each worker reuses the normalized catalog and the counterpoint tables, never a community or a random stream.
Within a simulation, the order of speakers, listeners and reactions is sequential.

```bash
experiments/run_all.sh --dry-run
experiments/run_all.sh --group early --seed 40203 --jobs 2
JOBS=4 experiments/run_all.sh --group main --reach 20
```

The preview counts files by name without running the model. Combine `--group`, `--seed` and `--reach` to select a
subset. On Apple Silicon the default worker count uses the number of performance cores when available. Override it
with `--jobs` or `JOBS`. Use `--out` to put a new batch in a separate directory. The shell script resolves relative
paths from the repository root. `analysis/measure.py --raw PATH` changes its input only, not where it writes measures.
Use a complete batch for the article totals.

Rerun the batch command after an interruption. It checks the gzip stream, stored parameters and requested logs
before skipping completed files. The example with counterpoint needs listeners at utterances 384 and 421. The batch
now records rounds 0 and 1 for that run. If an older file logged only round 0, the simulator regenerates the run and
replaces the file only if all previously recorded data match. Other incompatible files stop the batch. Use a fresh
output directory after changing the catalog, rules or tracked person, which are not fully identified by the file format.

### Numerical checks and timing

Only same-issue pairs can be counterpoints. The simulator stores their squared angles and opposition signs instead of
building the full similarity matrix. It preserves the original rounding before computing the angle. The audience
search compares squared distances, uses `Math.hypot` near the boundary and preserves listener order before sampling.

On learning a statement, the simulator updates the sum by the difference between two vectors. It rebuilds the sum
in memory order after at most 256 changes, for logged cosines, for counterpoint weights and near decision thresholds.
With the two supplied catalogs, 120 memory slots and 23 dimensions, a conservative component error bound relative
to a fresh sum is `(2 × 120 + 2 × 256) × 128 × 2⁻⁵²`, below `2.2 × 10⁻¹¹`. The sign rule falls back to the full sum
within `10⁻⁷` of zero. The gradual rule only takes the shortcut for norms at least 1, `|beta| ≤ 40`, and a draw more
than `10⁻⁶` from the estimated probability. The slope of the probability is bounded by `|beta|/4`.

```bash
node --test --test-concurrency=1 tests/*.test.mjs
python3 -B tests/test_analysis.py -v
node tests/benchmark.mjs --reach 20 --seed 40203 --repeat 3
```

The comparison tests and benchmark require Git, `tar` and a clone containing the original revision
`6f8bf2fb5e184fd9390d042b4a23c5c176abea0f`. They extract the old code and catalog to a temporary directory,
compare the complete decompressed outputs, and report compressed byte equality separately. The benchmark times
fresh processes, including compression and writes, alternating their order across repetitions. The Python tests
rebuild the example from new runs and check the analysis against the archived results in a temporary directory.

## Where each result comes from

| Article | Script | Output |
|---|---|---|
| Figures 2 to 9 | `analysis/figures.py` | `results/figures/Fig2.pdf` to `Fig9.pdf` |
| numbers in the text | `analysis/make_numbers.py` | `results/numbers.json` |
| Table 5, issues by direction | `analysis/make_numbers.py` | `results/tables/issues.tex` |
| Table 6, statements of the two blocs | `analysis/make_numbers.py` | `results/tables/blocs.tex` |
| statements of the example in the introduction | `analysis/make_numbers.py` | `results/tables/exchange.tex` |
| Online Resource 1, Table S2 | `analysis/make_numbers.py` | `results/tables/proposals.tex` |
| Online Resource 1, Table S3 | `analysis/make_numbers.py` | `results/tables/main_intervals.tex` |
| Online Resource 1, Tables S4 to S8 | `analysis/make_numbers.py` | `results/tables/neutral.tex`, `still.tex`, `listeners.tex`, `long.tex`, `gradual.tex` |

Keys of `numbers.json` use `com` for "with counterpoint", `sem` for "without counterpoint", `R20` for reach 20, and
`r100` for round 100.

## Catalog of opinions

The statements were written by Claude Sonnet 5.5 and scored by the same model. Both steps are sampled, so running
`catalog/generate_statements.py` or `catalog/score_statements.py` again gives a different catalog or slightly different
scores. The simulations of the article use the files in `catalog/data/`, and `catalog/build_scores.py` rebuilds the two
score matrices from the scoring passes.
