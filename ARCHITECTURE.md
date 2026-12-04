# Latentio architecture

This document describes how Latentio is built: the layers of the program, the
contracts between them, and how the architecture is planned to grow (other
statistical engines, other syntaxes, menus and dialogs) without changing what
the user sees.

Status: version 0.3.0 (December 2026).

## Principles

1. **The user interface knows nothing about R or lavaan.** It asks for an
   analysis to be run and shows the formatted result.
2. **Every result is checked.** Each feature has tests that compare Latentio
   with published values, with lavaan run by hand, or with Mplus.
3. **Nothing happens behind the researcher's back.** Latentio may *suggest*
   (for example a CFA model from an EFA), but the researcher confirms, and
   nothing is run until the researcher presses Run.
4. **Reproducible.** Every analysis can be exported as a complete R script
   that gives the same results without Latentio.
5. **Grow step by step.** A layer is generalized only when a second real user
   of it appears (a second engine, a second syntax), not in advance.

## Layers today (0.3.0)

```mermaid
flowchart TD
    A[Mplus-style input] --> P[Mplus parser<br/>mplus_parser.py, define.py]
    P --> J[Job<br/>analysis description]
    DF[Data file<br/>xlsx, sav, csv, dat] --> D
    J --> D[Data preparation<br/>engine.py, data_io.py<br/>MISSING, DEFINE, SPLITHALF]
    D --> R[lavaan engine<br/>engine.py runs r/engine.R]
    R --> H[Result dictionary<br/>JSON]
    H --> O1[Mplus-style output<br/>output_mplus.py, output_efa.py]
    H --> O2[Plots<br/>gui/plots.py]
    J --> S[lavaan R script<br/>rscript.py]
    O1 --> G[User interface<br/>gui/]
    O2 --> G
    S --> G
```

| Layer | Files | Input | Output |
|---|---|---|---|
| Parser | `opensem/mplus_parser.py`, `opensem/define.py` | input text | `Job` |
| Data | `opensem/data_io.py`, `engine.prepare_data` | `Job`, data file | pandas DataFrame |
| Engine | `opensem/engine.py`, `opensem/r/engine.R` | `Job`, DataFrame | result dictionary |
| Output | `opensem/output_mplus.py`, `opensem/output_efa.py` | `Job`, result | text (.out layout) |
| R script | `opensem/rscript.py` | `Job` | R code |
| EFA to CFA | `opensem/efa_to_cfa.py` | EFA result | suggested CFA input |
| Citation | `opensem/citation.py` | versions | APA, BibTeX, methods text |
| GUI | `opensem/gui/*.py` | all of the above | windows, tabs, dialogs |

### Parser and the `Job`

`parse_input(text) -> Job` reads the Mplus-style commands (TITLE, DATA,
VARIABLE, DEFINE, ANALYSIS, MODEL, MODEL INDIRECT, MODEL CONSTRAINT, OUTPUT)
and raises `MplusSyntaxError(section, message)` with a message meant for the
user. The `Job` (a dataclass) holds everything about the analysis: data file and
variable names, missing-value codes, DEFINE operations, estimator, options
(bootstrap, clustering, EFA settings, split half), requested output, and the
model. Today the model is stored as **lavaan model syntax**
(`job.model_lines`), which is the main place where lavaan is still built in
(see "Planned changes").

### Data preparation

`prepare_data(job, input_dir)` reads the data file (`read_data`), takes a random
half if `SPLITHALF` is used, applies missing-value codes and DEFINE, drops cases
without a cluster or group value, and keeps only the variables used. The same
steps are written into the R script, so that R gets exactly the same data.

### Engine contract (today)

`run_job(job, input_dir, ...)` writes the prepared data to a CSV file and a job
description to `job.json`, runs `Rscript r/engine.R job.json result.json`, and
reads `result.json`. Progress (bootstrap) is reported through a progress file;
Cancel kills the R process tree.

`job.json` fields:

| Field | Meaning |
|---|---|
| `data` | path of the prepared CSV |
| `model` | lavaan model syntax |
| `estimator`, `missing` | lavaan estimator and missing-data option |
| `ordered`, `group`, `cluster` | categorical variables, grouping and cluster variable |
| `bootstrap`, `bseed`, `cores`, `progress` | bootstrap draws, seed, processor cores, progress file |
| `standardized`, `sampstat`, `modindices` | requested output |
| `efa` | for TYPE = EFA: numbers of factors, items, rotation, epsilon/gamma, parallel analysis |

Result dictionary (main keys):

| Key | Content |
|---|---|
| `converged`, `error`, `warnings`, `iterations` | status of the estimation |
| `ntotal`, `nobs`, `ngroups`, `group_labels`, `data_rows` | sample sizes |
| `estimator`, `se_type`, `test_type`, `missing` | what was estimated |
| `fit` | fit measures (lavaan names, e.g. `chisq.scaled`, `rmsea.ci.lower`) |
| `partable` | parameters: `lhs`, `op`, `rhs`, `group`, `label`, `est`, `se`, ... |
| `std_all`, `std_lv`, `std_nox`, `r2` | standardized solutions, R-square |
| `modindices`, `sampstat`, `missing_patterns`, `coverage` | optional output |
| `boot` | bootstrap estimates and confidence intervals |
| `efa` | eigenvalues, parallel analysis, KMO, Bartlett, one entry per solution |
| `lavaan_version`, `r_version`, `elapsed` | versions and time |

The names follow lavaan today. The output formatters, the plots and the
EFA-to-CFA dialog use only this dictionary, never lavaan objects.

### User interface

`gui/main_window.py` holds the editor, the data panel and the result tabs.
A run happens in a background thread (`Worker`) that calls the parser, the
engine, the output formatter and the R script generator. Each run opens a
`ResultView` (`gui/results.py`) with the **Output** tab and, when available,
**Plots**; the **Input** and **lavaan R Script** tabs are optional (View menu).
Examples open read-only.

## Target architecture

```mermaid
flowchart TD
    A[Mplus-style syntax] --> PA[Mplus parser]
    B[SPSS-inspired syntax] --> PB[SPSS parser]
    C[Stata-style syntax] --> PC[Stata parser]
    M[Menus and dialogs] --> E
    PA --> E[Unified model representation]
    PB --> E
    PC --> E
    DF[Data file] --> F
    E --> F[Data preparation and validation<br/>MISSING, DEFINE, SPLITHALF]
    F --> BI[Backend interface<br/>capabilities + result schema]
    BI --> G1[lavaan engine<br/>CFA, SEM, EFA]
    BI --> G2[Other engines<br/>e.g. mclust for LPA]
    G1 --> H[Unified statistical results]
    G2 --> H
    G1 --> J[Reproducible R script]
    H --> I1[Mplus-style output]
    H --> I2[APA tables]
    H --> I3[Plots and diagram]
```

The R script is produced from the model and the chosen engine (it repeats the
analysis), not from the results.

## Planned changes

### Step 1 - Backend interface (before the LPA/LCA phase)

Needed as soon as a second engine arrives (for example mclust for latent
profile analysis). Small and low-risk:

- An abstract `Backend` class: `run(job, data, progress, cancel) -> Result`,
  plus `capabilities` (for example `{"cfa", "sem", "efa", "bootstrap",
  "complex"}`) so that the interface can hide or refuse what an engine cannot
  do, and `script(job)` for an engine that can export a reproducible script.
- The result dictionary written down as a **versioned schema**
  (`result_schema_version`), with the lavaan names kept as the schema names so
  that existing formatters and tests keep working.
- The current R/lavaan code becomes `LavaanBackend`; `run_job` chooses the
  backend from the analysis type.
- All existing tests must pass unchanged; they show at once if any result
  changes.

### Step 2 - Unified model representation (only when needed)

Only when a second input syntax (SPSS- or Stata-style) or menus and dialogs
that build models are actually developed:

- The parser produces a neutral description of the model (factors, paths,
  covariances, means, thresholds, labels, constraints, defined parameters).
- lavaan syntax becomes one "emitter" of that description; other engines get
  their own.
- Each syntax gets its own parser; all of them produce the same description.

Until then, the Mplus parser keeps producing lavaan syntax directly: a general
layer without a second user would add work and no benefit.

## Adding a feature today

1. Parser: read the new option into the `Job`; clear error messages.
2. Engine: pass it in `job.json`, compute it in `r/engine.R`, return it in the
   result dictionary.
3. Output: print it in `output_mplus.py` (or a new formatter).
4. R script: add the same step to `rscript.py`.
5. Tests: compare with lavaan by hand, published values or Mplus in
   `tests/test_opensem.py`; check that the R script reproduces the result.
6. Help: update the syntax reference in `gui/main_window.py`.

## Tests

- `tests/test_opensem.py` - numerical checks (published values, lavaan by
  hand, Mplus), errors, bootstrap, DEFINE, COMPLEX, EFA, EFA-to-CFA, and that
  every generated R script reproduces Latentio's results.
- `Latentio.exe --selftest report.txt` and `--selftest-gui report.txt` - run
  by `build.ps1` on the built program, so that a broken installer is never
  shipped.
