# Latentio validation

This document shows how the results of Latentio are checked, and where they
agree with other software. Every number below is produced by the automatic test
suite (`tests/test_opensem.py`), which runs before every release; the installer
is built only if the program also passes its self-tests (`Latentio.exe
--selftest`). Anyone can repeat the checks (see "Repeating the checks").

Latentio 0.3.0, test environment with lavaan 0.6-17, December 2026. The
installer contains the version of lavaan that is current on CRAN when it is
built; differences between lavaan versions are noted where they matter.

## How results are checked

1. **Published reference values**: results of classic data sets as published
   in the lavaan documentation.
2. **lavaan by hand**: the same model written directly in lavaan (without
   Latentio's translation of the Mplus-style input); results must be identical.
3. **Independent implementation**: for MLR, the estimates, robust standard
   errors and chi-square scaling are computed again from the formulas in
   Python, without lavaan.
4. **Mplus**: comparisons of Latentio with Mplus 8.3 on the same data.
5. **Reproducibility**: the R script that Latentio writes is run in R, and its
   results must equal Latentio's.

Tolerance: differences below 0.001 for reported values (three decimals, as in
the output); identity checks (R script, lavaan by hand) use 0.000001.

## 1. Published reference values

Holzinger & Swineford (1939), 3-factor CFA, ML (`examples/ex1_cfa.inp`):

| Statistic | Latentio | Reference |
|---|---:|---:|
| Chi-square | 85.306 | 85.306 |
| df | 24 | 24 |
| CFI | 0.931 | 0.931 |
| TLI | 0.896 | 0.896 |
| RMSEA | 0.092 | 0.092 |
| Log-likelihood | -3737.745 | -3737.745 |
| AIC | 7535.490 | 7535.490 |
| BIC | 7646.703 | 7646.703 |
| Sample-size adjusted BIC | 7551.560 | 7551.560 |
| Modification index, visual BY x9 | 36.411 | 36.411 |
| Modification index, x7 WITH x8 | 34.145 | 34.145 |

Political democracy SEM (Bollen, 1989), ML: chi-square 38.125, df = 35
(reference: 38.125, df = 35).

## 2. Latentio vs. lavaan written by hand

| Analysis | Checked | Result |
|---|---|---|
| CFA with equality constraints `(1)`, incl. fixed first loading | chi-square 62.699, df = 25 | identical |
| Regression on covariates, MLR | chi-square 35.464, df = 16 | identical |
| Categorical CFA (WLSMV) | scaled chi-square 74.384, CFI 0.962 | identical |
| Mediation, MODEL INDIRECT | a\*b = 0.311 (SE 0.055), serial a\*d\*e = 0.008, total 0.649 (SE 0.091) | identical |
| MODEL CONSTRAINT | NEW ab = a\*b = 0.311 | identical |
| Bootstrap intervals | percentile and bias-corrected limits on the same draws | identical to lavaan's formulas |
| TYPE = COMPLEX with CLUSTER (MLR) | scaled chi-square 111.034, cluster-robust SE | identical |
| EFA, 1 to 4 factors, GEOMIN | 3-factor chi-square 22.897; all rotated loadings | identical (largest difference < 0.000001) |
| DEFINE | centering, interactions, MEAN(), LOG() | identical to direct computation |

EFA additions computed by Latentio (Holzinger & Swineford, 9 tests): first
eigenvalue 3.216; parallel analysis suggests 3 factors; KMO = 0.752; Bartlett's
chi-square = 904.097. KMO and Bartlett's test are computed with the R package
psych.

## 3. MLR: independent validation

ESTIMATOR = MLR is checked in three separate parts, against an independent
implementation written from the formulas in Python (numpy/scipy only; no
lavaan, no Latentio code): the **parameter estimates** (ML), the **robust
standard errors** (sandwich estimator A⁻¹BA⁻¹ with the observed information)
and the **scaled chi-square**. The chi-square correction is checked through its
parts: the H0 and H1 scaling correction factors, the chi-square scaling
correction factor, and the scaled chi-square, CFI, TLI and RMSEA computed from
them.

| Model | N | Parameters | Largest difference Latentio vs. Python |
|---|---:|---:|---|
| test1: 3-factor CFA (Holzinger & Swineford) | 301 | 30 | estimates 1.1e-06, robust SE 6.1e-07 |
| test2: CFA with a cross-loading and a residual covariance | 301 | 32 | estimates 3.9e-07, robust SE 9.0e-08 |
| test3: SEM, political democracy (Bollen) | 75 | 42 | estimates 7.4e-06, robust SE 3.2e-06 |

In all three models the H0 and H1 scaling correction factors, the chi-square
scaling correction factor, the scaled chi-square, CFI, TLI, RMSEA and the
baseline chi-square agree to at least five decimals.

The same three inputs were run in **Mplus 8.3** (Information matrix: OBSERVED).
Every value Mplus prints agrees with the independent Python results within
Mplus's rounding: the number of parameters, H0 and H1 log-likelihoods, H0 and
H1 scaling correction factors, the scaled chi-square and its scaling correction
factor, RMSEA, CFI, TLI, the baseline chi-square, and all parameter estimates
and robust standard errors (largest difference 0.0005, i.e. the rounding of 3
decimals).

| Model | Mplus 8.3 chi-square (scaling factor) | Latentio | H0 / H1 scaling factors (Mplus) | H0 / H1 (Latentio) |
|---|---|---|---|---|
| test1 | 87.132 (0.9790) | 87.132 (0.9790) | 1.0933 / 1.0425 | 1.0933 / 1.0425 |
| test2 | 45.420 (1.0127) | 45.420 (1.0127) | 1.0630 / 1.0425 | 1.0630 / 1.0425 |
| test3 | 41.401 (0.9209) | 41.401 (0.9209) | 1.0091 / 0.9690 | 1.0091 / 0.9690 |

Details, every parameter, and the formulas:
[validation/VALIDATION_REPORT.md](validation/VALIDATION_REPORT.md).

## 4. Latentio vs. Mplus 8.3

| Model | Result |
|---|---|
| MLR: CFA, CFA with cross-loading and residual covariance, SEM (section 3) | Estimates, robust SE, H0/H1 scaling factors, scaled chi-square, CFI, TLI, RMSEA agree within Mplus's rounding |
| Full mediation model, WLSMV: 450 cases, 22 ordinal indicators, indirect effects (the author's research data, not published) | Estimates, chi-square, CFI, RMSEA and indirect effects agree with Mplus 8.3 to three decimals |

**Known difference.** With `TYPE = COMPLEX` and `CATEGORICAL` variables (WLSMV),
Mplus also uses the clustering when it computes the estimates, while lavaan
corrects only the standard errors and the chi-square. Estimates can therefore
differ from Mplus for this type of model. Latentio prints a note in the output
when this applies. Without COMPLEX, the same model agreed with Mplus to three
decimals.

Standard errors of WLSMV models: lavaan 0.7-3 and newer compute them with an
observed-information "bread" by default; Latentio asks lavaan for the classic
(expected) version, as Mplus uses.

**Pending.** EFA (TYPE = EFA) has been checked against lavaan, not yet against
Mplus on real data. Comparisons sent by users are welcome (see below).

## 5. Reproducibility: the lavaan R script

For each of these analyses the generated R script was run in R, and its
estimates and standard errors were compared with Latentio's. The largest
difference was 0 (to 0.000001) in every case: CFA (ML), SEM (MLR),
categorical CFA (WLSMV), Mplus .dat file, DEFINE + MODEL CONSTRAINT,
grouping + missing-value codes, TYPE = COMPLEX, EFA (1 to 4 factors) and a CFA
on a random half of the sample (SPLITHALF).

With BOOTSTRAP the draws are random, so bootstrap standard errors and intervals
from the script agree with Latentio within Monte Carlo error; point estimates
are identical.

## 6. Errors are reported, not hidden

The tests also check that wrong input gives a clear message instead of a crash
or a silently wrong model, for example: unknown variables, missing DATA FILE,
a command not on a new line, a label in the middle of a line (which would
otherwise equalize parameters silently), BOOTSTRAP with MLR, an EFA with too
many factors, and a list of variable names placed in the wrong command.

## Data used

| File | Source |
|---|---|
| `examples/hs.csv` | Holzinger, K. J., & Swineford, F. (1939). *A study in factor analysis: The stability of a bi-factor solution.* University of Chicago. Data as distributed with the R package lavaan (`HolzingerSwineford1939`). |
| `examples/poldem.csv` | Bollen, K. A. (1989). *Structural equations with latent variables.* Wiley. Data as distributed with lavaan (`PoliticalDemocracy`); 13 missing values were added on purpose for the missing-data example. |
| `examples/hs_ordinal.xlsx`, `examples/hs_mplus.dat` | Derived from the Holzinger & Swineford data (4 ordered categories; Mplus .dat format). |
| `examples/mediation.csv` | Simulated data (300 cases); not real persons. |

## Repeating the checks

From the source code, with R, lavaan, jsonlite and psych installed:

```
pip install PySide6 pandas openpyxl pyreadstat scipy
python tests/test_opensem.py
python validation/python/compare_results.py
```

The script prints every comparison and ends with `ALL TESTS PASSED`.

## Reporting a difference

If Latentio gives a different result from Mplus or lavaan on your data, please
open an issue at <https://github.com/tihomirveselinovic/Latentio/issues> with
the Latentio input and output and the other program's output (data only if you
may share them). Confirmed comparisons are added to this document.

## References

Rosseel, Y. (2012). lavaan: An R package for structural equation modeling.
*Journal of Statistical Software, 48*(2), 1–36. https://doi.org/10.18637/jss.v048.i02

Revelle, W. (2024). *psych: Procedures for psychological, psychometric, and
personality research* (R package). Northwestern University.
https://CRAN.R-project.org/package=psych
