# Polarization without puppeteers

Code, data, and results of the article *Polarization without puppeteers: counterpoint, reach, and the persistence of
division*, by Gabriel Rocha de Souza (ORCID [0009-0006-4704-0407](https://orcid.org/0009-0006-4704-0407)) and Rodrigo da Silva
Guerra (ORCID [0000-0003-4011-0901](https://orcid.org/0000-0003-4011-0901)), Universidade Federal do Rio Grande.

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
| `results/response/`, `results/offers/`, `results/sensitivity/` | reply probability, outside offers, and sensitivity of the classification (Online Resource 1, Sections S11 to S13) |

## Requirements

Node.js 23, Python 3.12 with the packages of `requirements.txt`, and a LaTeX installation (the figures are typeset with
LaTeX). The simulator has no external dependencies.

```bash
pip install -r requirements.txt
```

## Reproducing the results

The numbers, tables, and figures follow from the measures stored in `results/`, in about a minute:

```bash
python3 analysis/verify_revision.py
```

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

After measuring the original grid, reconstruct the final-state coverage used in Fig. 4, then run `make_numbers.py`
and `figures.py` again:

```bash
python3 analysis/coverage.py --raw-main results/raw/main --reference results/measures/main.json --out results/measures/coverage_main.json
```

`results/revision_numbers.json` contains audited summaries for the revision, including paired comparisons and the
optional N1, N3 and N4 runs. `make_numbers.py` includes it under `revision` without changing the original keys. Its
source digests identify the per-seed audit files used to generate the summary. The optional conditions are not part
of the original 5,562-run grid; use the separate commands below. The short route uses the deposited coverage and
revision summaries. Reproducing the original grid does not by itself regenerate summaries of the optional arms.
The six source files in `results/revision_inputs/` include the measured records for N1, N3 and N4. The verification
command checks their hashes and reconstructs the exact revision summary in memory. The deposited data are
measurements and audit summaries, not the complete raw simulation archive. The simulation commands regenerate raw
outputs from the frozen catalog; they do not regenerate the text catalog or require a language-model account.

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
paths from the repository root. To measure a batch outside the reference directory, pass both `--raw INPUT` and
`--out OUTPUT` to `analysis/measure.py`. Use a complete batch for the article totals.

Rerun the batch command after an interruption. It checks the gzip stream, stored parameters and requested logs
before skipping completed files. The example with counterpoint needs listeners at utterances 384 and 421. The batch
now records rounds 0 and 1 for that run. If an older file logged only round 0, the simulator regenerates the run and
replaces the file only if all previously recorded data match. Other incompatible files stop the batch. Use a fresh
output directory after changing the catalog, rules or tracked person, which are not fully identified by the file format.

### N1: uniform choice on the same issue

The original batch does not run these optional conditions. Use a new output directory:

```bash
experiments/run_all.sh --group n1 --out /path/to/n1/raw
experiments/run_all.sh --group n1-reference --out /path/to/n1/raw
python3 analysis/measure.py --raw /path/to/n1/raw --out /path/to/n1 n1 n1-reference
```

`n1` runs the 100 main seeds at reach 20. When the speaker has a pending rejection and remembers other statements
on that issue, this condition chooses uniformly among those statements. The original condition uses the same
candidates with angular weighting. Both consume the rejection once and use the usual memory-wide draw if there
is no alternative. Both use the existing choice draw; diagnostics use no random draws. `n1-reference` reruns the
two original arms only to record diagnostics and check that the earlier data are unchanged.

These groups keep listener logs at round indices 50 and 100 (including both intermediate receptions and final
outcomes in the analysis), and counters in successive 100-round windows. The counters distinguish turns with a
pending rejection, eligible turns, turns with no alternative, eligible turns without a reply, replies, opposed
replies, sign-rule ties, utterances, receptions and rejections. In the silent control, eligibility is logged but
does not trigger a reply. Opt-in raw filenames carry a configuration fingerprint; existing files are checked
against their stored options before reuse. The original batch still uses its canonical filenames.

### N3: frequency of replying

```bash
experiments/run_all.sh --group n3 --out /path/to/n3/raw
python3 analysis/measure.py --raw /path/to/n3/raw --out /path/to/n3 n3
```

The N3 grid runs the 100 main seeds at reach 20 for each of five probabilities (0.05, 0.10, 0.25, 0.50 and 0.75).
Apply the probability once per turn, only when there is a pending rejection and at least one eligible same-issue
alternative. The independent reply-gate stream does not change the original choice draw. A declined response
consumes the rejection, uses that draw to sample the entire memory and has no parent. The explicit extremes
`--reply-probability 0` and `--reply-probability 1` reproduce the silent and weighted arms, respectively. The batch
does not rerun those endpoints; it retains the N1 logging windows and adds no new measurement definitions.

### N4: mixed local and global audiences

```bash
experiments/run_all.sh --group n4 --out /path/to/n4/raw
python3 analysis/measure.py --raw /path/to/n4/raw --out /path/to/n4 n4
```

For each of the 100 main seeds, N4 runs with and without counterpoints. For each turn, `--reach 3 --global-slots 5`
draws up to 15 eligible local listeners, then fills the audience to 20 from the remaining agents, excluding the
speaker. The global draws use a separate random stream; a global draw can still pick a nearby listener. The
model delivers to the local draws first, then to the global draws. Setting `--global-slots 0` preserves the
original audience rule. The raw output records filled local and global slots, local shortfalls, actual distances,
and reception rejections by sampling origin and distance, in 100-round windows.

### Finer reply probabilities

```bash
experiments/run_all.sh --group fine --out /path/to/fine/raw
python3 analysis/response.py /path/to/response.json --historic /path/to/n1/raw/n1-reference /path/to/n3/raw/n3 --fine /path/to/fine/raw/fine
python3 analysis/gates.py /path/to/fine/raw/fine /path/to/response.json /path/to/gates.json
```

The `fine` group repeats the N3 design at four probabilities chosen after seeing the N3 results (0.30, 0.35, 0.40
and 0.45), 400 runs with the same 100 seeds. It changes only the list of probabilities, not the simulator.
`response.py` counts the outcomes at round 3,000 for the eleven probabilities from 0 to 1, with paired comparisons
between neighboring values, the shares of eligible turns, replies and late rejections, and bounds for the share of
pending rejections that were overwritten before the listener spoke. `gates.py` reports which of the three criteria
of strict polarization fail in communities with two blocs. `results/response/` holds both outputs.

### Outside offers

```bash
experiments/run_all.sh --group n6 --out /path/to/n6/raw
python3 analysis/offers.py /path/to/n1/raw/n1-reference /path/to/n1/n1-reference.json /path/to/n6/raw/n6 /path/to/offers
```

With `--renew 0.001`, after the reactions to each utterance the simulator draws, with probability 0.001, one
statement and one person uniformly and offers the statement to that person. The person applies the usual sign rule
and, on accepting a statement not yet remembered, forgets one at random. An offer moves nobody, changes no pending
rejection, triggers no reply and is not counted as an utterance. A separate random stream fixes the schedule of
offers, so both arms of a seed receive the same offers. The raw output lists each offer with its outcome: `rejected`,
`known`, `learned`, or `return` when nobody in the community remembered the issue. The group runs the 100 main seeds
at reach 20 with and without counterpoints, and `--renew 0` reproduces the original runs. `offers.py` compares
these 200 runs with the `n1-reference` runs of the same seeds. `results/offers/` holds one row per run, the paired
differences, and the summary.

### Sensitivity of the classification

```bash
python3 analysis/sensitivity.py /path/to/historic --raw results/raw/main results/raw/neutral /path/to/n1/raw/n1-reference /path/to/n3/raw/n3 --measures /path/to/n1/n1-reference.json /path/to/n3/n3.json
python3 analysis/sensitivity.py /path/to/fine --fine /path/to/fine/raw/fine
```

`sensitivity.py` repeats the classification at round 3,000 with cosine distance thresholds of 0.4, 0.5 and 0.6,
minimum bloc sizes of 2.5%, 5% and 10%, and minimum shares of 90%, 95% and 99% in the sign checks. It also computes
a continuous opposition, the mean of max(0, −cosine) over all pairs of people. The first command checks its counts
against the stored measures and `results/revision_numbers.json` before writing. `results/sensitivity/` holds the
tables, with one row per community in `communities.csv`, per cut in `cuts.csv` and per condition in `summary.csv`.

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
python3 -B tests/test_sensitivity.py -v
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
