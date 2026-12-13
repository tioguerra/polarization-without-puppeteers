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

To repeat the simulations from the beginning (about 6,200 runs and 5 GB of raw output in `results/raw/`), and then
measure them:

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
