# Latentio

*Formerly OpenSEM-Studio (renamed in version 0.2.1 to avoid confusion with other projects).*

**Download:** see [Releases](https://github.com/tihomirveselinovic/Latentio/releases) for the Windows installer.

Author: Tihomir Veselinović (tihomir.veselinovic@gmail.com)

Free structural equation modeling for Windows, with Mplus-style syntax.

Latentio reads Mplus-style input (`.inp`), runs the model with the R package
[lavaan](https://lavaan.ugent.be) (with `mimic = "Mplus"`), and prints the results in the
layout of an Mplus output file. R and lavaan are bundled in the installer, so users install
one program and nothing else.

- **Free and open.** Latentio is free software (GPL v3) for every researcher, now and in the future.
- **Reproducible.** Every analysis can be saved and re-run; Latentio also writes a complete R (lavaan)
  script that reproduces the results without Latentio.
- **Transparent.** Open source code, documented architecture ([ARCHITECTURE.md](ARCHITECTURE.md)), and
  results checked against published values, lavaan and Mplus ([VALIDATION.md](VALIDATION.md)).

Latentio is not affiliated with Mplus or Muthén & Muthén.

## Version 0.3

- Exploratory factor analysis: `TYPE = EFA 1 4;` with `ROTATION = GEOMIN` (default, as in Mplus),
  OBLIMIN, QUARTIMIN, PROMAX, VARIMAX and others; eigenvalues, parallel analysis, KMO and Bartlett's
  test, scree plot; categorical items (WLSMV, polychoric correlations)
- From EFA to CFA: **Suggest CFA model…** proposes a CFA from an EFA solution; the researcher reviews,
  changes and confirms it, and nothing runs until the researcher presses Run
- `SPLITHALF = 1;` / `SPLITHALF = 2;`: EFA on one random half of the cases, CFA on the other
- Result tabs: **Output**, **Plots**, and optionally (View menu) **Input** and **lavaan R Script**
  (a complete R script that reproduces the analysis; Copy / Save as .R)
- Examples open read-only

## Version 0.2

Phase 2 (mediation):

- `MODEL INDIRECT`: `y IND x;` (total, total indirect, all specific indirect and direct effects),
  `y IND m x;`, serial paths `y IND m2 m1 x;`, `y VIA m x;` — unstandardized and STDYX/STDY/STD
- `MODEL CONSTRAINT`: `NEW(...)` parameters, equality and inequality constraints
- `DEFINE`: interactions and arithmetic, `MEAN()`, `SUM()`, `LOG`, `EXP`, `SQRT`, `ABS`,
  `CENTER ... (GRANDMEAN)`, `STANDARDIZE` (moderated mediation)
- `ANALYSIS: BOOTSTRAP = n; BSEED = n;` with `CINTERVAL`, `CINTERVAL(BOOTSTRAP)` (percentile) and
  `CINTERVAL(BCBOOTSTRAP)` (bias-corrected); runs on all processor cores but one, with progress and Cancel

Phase 1:

- CFA and SEM: `BY`, `ON`, `WITH`, `PON`, `PWITH`, variances, `[means]`, `[u$1]` thresholds
- `@` fixed values, `*` free / starting values, labels and `(1)` equality constraints
- Estimators: ML, MLR, MLM, MLMV, WLSMV, WLSM, WLS, ULSMV, ULS, GLS
- Missing data: FIML (ML family), pairwise (WLS family); `MISSING = ALL (-999)` etc.
- Data: Excel (.xlsx), SPSS (.sav), CSV/TXT, Mplus .dat (with `NAMES`)
- Output: model fit, MODEL RESULTS, STDYX / STDY / STD, R-SQUARE, CINTERVAL,
  MODINDICES, SAMPSTAT

Planned next: multiple-group analysis and measurement invariance (0.4), latent profile analysis,
APA tables in Word, path diagram, Excel export.

## Files

| Path | Purpose |
|---|---|
| `run_opensem.py` | starts the program |
| `opensem/mplus_parser.py` | Mplus syntax → lavaan model |
| `opensem/data_io.py` | reading data files |
| `opensem/engine.py`, `opensem/r/engine.R` | runs lavaan through Rscript |
| `opensem/output_mplus.py`, `opensem/output_efa.py` | Mplus-style output |
| `opensem/rscript.py` | reproducible lavaan R script |
| `opensem/efa_to_cfa.py` | CFA suggested from an EFA solution |
| `opensem/gui/` | Qt main window, result tabs, plots, dialogs |
| `examples/` | example inputs and data (sources in [VALIDATION.md](VALIDATION.md#data-used)) |
| `tests/test_opensem.py` | accuracy tests (see [VALIDATION.md](VALIDATION.md)) |
| `ARCHITECTURE.md` | how the program is built and how it will grow |
| `build_installer.bat`, `build/` | builds the Windows installer |

## Building the Windows installer

On a Windows 10/11 computer with internet, double-click `build_installer.bat`.
It downloads a private copy of Python, R 4.5.1, lavaan and psych, builds the program with
PyInstaller, tests it, and makes `dist/Latentio-<version>-setup.exe` and a portable zip.

## Running from source (developers)

Install R with the packages `lavaan`, `jsonlite` and `psych`, then:

```
pip install PySide6 pandas openpyxl pyreadstat
python run_opensem.py
python tests/test_opensem.py
```

## Citation

In the program, **Help → How to cite** copies the citation (APA, BibTeX, or a sentence for the
Methods section). When you publish results, cite Latentio and lavaan: Rosseel, Y. (2012). lavaan:
An R package for structural equation modeling. *Journal of Statistical Software, 48*(2), 1–36.
If you report KMO or Bartlett's test from an EFA, also cite the R package psych (Revelle).

## License

GNU General Public License v3 or later (see `LICENSE`).
