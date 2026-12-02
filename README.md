# Latentio

*Formerly OpenSEM-Studio (renamed in version 0.2.1 to avoid confusion with other projects).*

**Download:** see [Releases](https://github.com/tihomirveselinovic/Latentio/releases) for the Windows installer.

Author: Tihomir Veselinović (tihomir.veselinovic@gmail.com)

Free structural equation modeling for Windows, with Mplus-style syntax.

Latentio reads Mplus-style input (`.inp`), runs the model with the R package
[lavaan](https://lavaan.ugent.be) (with `mimic = "Mplus"`), and prints the results in the
layout of an Mplus output file. R and lavaan are bundled in the installer, so users install
one program and nothing else.

Latentio is not affiliated with Mplus or Muthén & Muthén.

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

Planned next: multiple-group analysis and measurement invariance, latent profile analysis, APA tables in Word, path diagram, Excel export.

## Files

| Path | Purpose |
|---|---|
| `run_opensem.py` | starts the program |
| `opensem/mplus_parser.py` | Mplus syntax → lavaan model |
| `opensem/data_io.py` | reading data files |
| `opensem/engine.py`, `opensem/r/engine.R` | runs lavaan through Rscript |
| `opensem/output_mplus.py` | Mplus-style output |
| `opensem/gui/` | Qt main window and syntax editor |
| `examples/` | example inputs and data |
| `tests/test_opensem.py` | accuracy tests (reference values) |
| `build_installer.bat`, `build/` | builds the Windows installer |

## Building the Windows installer

On a Windows 10/11 computer with internet, double-click `build_installer.bat`.
It downloads a private copy of Python, R 4.5.1 and lavaan, builds the program with
PyInstaller, tests it, and makes `dist/Latentio-<version>-setup.exe` and a portable zip.

## Running from source (developers)

Install R with the packages `lavaan` and `jsonlite`, then:

```
pip install PySide6 pandas openpyxl pyreadstat
python run_opensem.py
python tests/test_opensem.py
```

## Citation

When you publish results, cite lavaan: Rosseel, Y. (2012). lavaan: An R package for
structural equation modeling. *Journal of Statistical Software, 48*(2), 1–36.

## License

GNU General Public License v3 or later (see `LICENSE`).
