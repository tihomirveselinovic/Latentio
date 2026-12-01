"""Validation tests for OpenSEM-Studio.  Run:  python tests/test_opensem.py
Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from opensem.engine import find_rscript, run_input  # noqa: E402
from opensem.mplus_parser import MplusSyntaxError, parse_input  # noqa: E402
from opensem.output_mplus import format_output  # noqa: E402

EX = os.path.join(ROOT, "examples")
failures = []


def check(name, got, expected, tol=0.0015):
    ok = abs(got - expected) <= tol
    print(f"  {'OK ' if ok else 'BAD'} {name:<28} got {got:10.3f}   expected {expected:10.3f}")
    if not ok:
        failures.append(name)


def direct_lavaan(model, data, estimator="ML", missing="ml", extra=""):
    """Fit the same model directly in R/lavaan (reference values)."""
    code = f"""
suppressPackageStartupMessages({{library(lavaan); library(jsonlite)}})
d <- read.csv('{data}'); names(d) <- toupper(names(d))
fit <- sem('{model}', data=d, estimator='{estimator}', mimic='Mplus', missing='{missing}' {extra})
cat(toJSON(list(fit=as.list(fitMeasures(fit)), est=parameterEstimates(fit)$est, se=parameterEstimates(fit)$se), digits=NA, auto_unbox=TRUE))
"""
    with tempfile.NamedTemporaryFile("w", suffix=".R", delete=False) as fh:
        fh.write(code)
    out = subprocess.run([find_rscript(), "--vanilla", fh.name], capture_output=True, text=True)
    os.unlink(fh.name)
    return json.loads(out.stdout)


print("1. Holzinger-Swineford 3-factor CFA, ML (published reference values)")
job, r = run_input(open(os.path.join(EX, "ex1_cfa.inp")).read(), EX)
f = r["fit"]
for k, v in [("chisq", 85.306), ("df", 24), ("cfi", 0.931), ("tli", 0.896), ("rmsea", 0.092),
             ("logl", -3737.745), ("aic", 7535.490), ("bic", 7646.703), ("bic2", 7551.560)]:
    check(k, f[k], v, 0.0015 if abs(v) < 100 else 0.002)
mi = {(m["lhs"], m["op"], m["rhs"]): m["mi"] for m in r["modindices"]}
check("MI visual BY x9", mi[("VISUAL", "=~", "X9")], 36.411)
check("MI x7 WITH x8", mi[("X7", "~~", "X8")], 34.145)

print("2. Political democracy SEM (Bollen, 1989), ML, complete data")
inp = open(os.path.join(EX, "ex2_sem_mlr.inp")).read()
inp = inp.replace("poldem.csv", os.path.join(HERE, "poldem_full.csv").replace("\\", "/")).replace("MLR", "ML")
job, r = run_input(inp, EX)
check("chisq", r["fit"]["chisq"], 38.125)
check("df", r["fit"]["df"], 35)

print("3. Same models: OpenSEM-Studio translation vs. lavaan written by hand")
hs = os.path.join(EX, "hs.csv").replace("\\", "/")
cases = [
    ("equal loadings (1) incl. fixed first loading",
     "MODEL: visual BY x1-x3; textual BY x4 x5 x6 (1); speed BY x7* x8 x9; speed@1; x7 WITH x8;",
     "VISUAL =~ X1+X2+X3\\nTEXTUAL =~ a*X4 + a*X5 + a*X6\\nSPEED =~ NA*X7+X8+X9\\nSPEED~~1*SPEED\\nX7~~X8",
     "ML", "ml"),
    ("regression on covariates, MLR",
     "ANALYSIS: ESTIMATOR = MLR;\nMODEL: visual BY x1-x3; textual BY x4-x6; visual textual ON ageyr sex;",
     "VISUAL =~ X1+X2+X3\\nTEXTUAL =~ X4+X5+X6\\nVISUAL ~ AGEYR+SEX\\nTEXTUAL ~ AGEYR+SEX",
     "MLR", "ml"),
]
for name, model, lav, est, miss in cases:
    usev = "x1-x9 ageyr sex" if "ageyr" in model else "x1-x9"
    job, r = run_input(f"DATA: FILE = hs.csv;\nVARIABLE: USEVARIABLES = {usev};\n{model}", EX)
    ref = direct_lavaan(lav, hs, est, miss)
    key = "chisq.scaled" if est == "MLR" else "chisq"
    check(f"{name}: chi-square", r["fit"][key], ref["fit"][key], 1e-6)
    check(f"{name}: df", r["fit"]["df"], ref["fit"]["df"], 0)

print("4. Categorical CFA (WLSMV) vs. lavaan by hand")
job, r = run_input(open(os.path.join(EX, "ex3_cfa_categorical.inp")).read(), EX)
import pandas as pd  # noqa: E402
tmp = os.path.join(tempfile.gettempdir(), "hs_ord.csv")
pd.read_excel(os.path.join(EX, "hs_ordinal.xlsx")).to_csv(tmp, index=False)
ref = direct_lavaan("VISUAL =~ X1+X2+X3\\nTEXTUAL =~ X4+X5+X6\\nSPEED =~ X7+X8+X9", tmp.replace("\\", "/"),
                    "WLSMV", "pairwise", ", ordered=paste0('X',1:9)")
check("chi-square (scaled)", r["fit"]["chisq.scaled"], ref["fit"]["chisq.scaled"], 1e-6)
check("CFI (scaled)", r["fit"]["cfi.scaled"], ref["fit"]["cfi.scaled"], 1e-6)

print("5. Input errors are reported, not crashed")
for bad in ["DATA: FILE = hs.csv;\nMODEL: f BY x1 x2 x99;", "MODEL: f BY x1;", "DATA: FILE = hs.csv; MODEL: f BY x1@ x2;"]:
    try:
        run_input(bad, EX)
        print("  BAD no error for:", bad.replace("\n", " "))
        failures.append(bad)
    except MplusSyntaxError as e:
        print("  OK ", e.message)

print("6. Output renders for every example")
for f in sorted(os.listdir(EX)):
    if f.endswith(".inp"):
        job, r = run_input(open(os.path.join(EX, f)).read().replace("BOOTSTRAP = 5000", "BOOTSTRAP = 50"), EX)
        txt = format_output(job, r)
        ok = "THE MODEL ESTIMATION TERMINATED NORMALLY" in txt and "MODEL RESULTS" in txt
        print(f"  {'OK ' if ok else 'BAD'} {f}")
        if not ok:
            failures.append(f)

# ======================================================================= phase 2
print("7. Mediation: indirect effects vs. lavaan written by hand (no bootstrap)")
med = os.path.join(EX, "mediation.csv").replace("\\", "/")
inp = """DATA: FILE = mediation.csv;
VARIABLE: USEVARIABLES = x w m y;
MODEL: m ON x (a); w ON x m;\ny ON m (b);\ny ON w x;
MODEL INDIRECT: y IND x; y IND w m x;
MODEL CONSTRAINT: NEW(ab); ab = a*b;"""
job, r = run_input(inp, EX)
d = {row["lhs"]: row for row in r["partable"] if row["op"] == ":="}
ref = direct_lavaan("M ~ a*X\\nW ~ c*X + d*M\\nY ~ b*M + e*W + f*X\\n"
                    "ind1 := a*b\\nind2 := c*e\\nind3 := a*d*e\\ntot := a*b + c*e + a*d*e + f", med)
pe = ref["est"], ref["se"]
# reference rows: the 4 := rows are the last ones of parameterEstimates
ind1, ind2, ind3, tot = list(zip(pe[0], pe[1]))[-4:]
spec = {tuple(p): n for b in job.effects for p, n in b["specific"]}
check("a*b estimate", d[spec[("X", "M", "Y")]]["est"], ind1[0], 1e-6)
check("a*b delta-method SE", d[spec[("X", "M", "Y")]]["se"], ind1[1], 1e-6)
check("serial a*d*e estimate", d[spec[("X", "M", "W", "Y")]]["est"], ind3[0], 1e-6)
check("total effect", d[job.effects[0]["total"]]["est"], tot[0], 1e-6)
check("total effect SE", d[job.effects[0]["total"]]["se"], tot[1], 1e-6)
check("NEW ab = a*b", d["AB"]["est"], ind1[0], 1e-6)
check("number of specific paths", len(job.effects[0]["specific"]), 3, 0)

print("8. DEFINE: interaction and centering vs. pandas")
import pandas as pd  # noqa: E402
from opensem.engine import prepare_data  # noqa: E402
job = parse_input("DATA: FILE = mediation.csv;\nVARIABLE: USEV = x w m y xw sc;\n"
                  "DEFINE: CENTER x w (GRANDMEAN); xw = x*w; sc = MEAN(m y) + LOG(y)/2;\nMODEL: m ON x w xw;")
from opensem.data_io import read_data  # noqa: E402
from opensem.define import apply_define  # noqa: E402
df = apply_define(read_data(os.path.join(EX, "mediation.csv")), job.define_ops)
raw = pd.read_csv(os.path.join(EX, "mediation.csv"))
xc, wc = raw.x - raw.x.mean(), raw.w - raw.w.mean()
check("centered x mean", df["X"].mean(), 0.0, 1e-9)
check("x*w (centered)", float((df["XW"] - xc * wc).abs().max()), 0.0, 1e-9)
check("MEAN() + LOG()/2", float((df["SC"] - ((raw.m + raw.y) / 2 + __import__("numpy").log(raw.y) / 2)).abs().max()), 0.0, 1e-9)

print("9. Bootstrap intervals vs. lavaan's own formulas on the same draws")
code = f"""
suppressPackageStartupMessages(library(lavaan))
ex <- parse('{os.path.join(ROOT, "opensem", "r", "engine.R").replace(chr(92), "/")}')
for (e in ex) if (grepl('^(boot_summary|norm_inter) <-', paste(deparse(e)[1], collapse=''))) eval(e)
d <- read.csv('{med}'); names(d) <- toupper(names(d))
set.seed(1)
fit <- sem('M ~ a*X\\nY ~ b*M + X\\nab := a*b', data=d, se='bootstrap', bootstrap=400, mimic='Mplus')
B <- lavInspect(fit, 'boot')
pe <- parameterEstimates(fit)
free <- pe$op != ':=' & !is.na(pe$se) & pe$se > 0 & pe$op %in% c('~','~~','~1')
est0 <- coef(fit)
sm <- boot_summary(B, est0)
pc <- parameterEstimates(fit, boot.ci.type='perc')
bc <- parameterEstimates(fit, boot.ci.type='bca.simple')
idx <- match(names(est0), paste0(pe$lhs, pe$op, pe$rhs)); idx <- seq_along(est0)
rows <- which(pe$free > 0 | (pe$op %in% c('~','~~','~1') & pe$se > 0))
rows <- pc$op != ':=' & pc$se > 0
cat(max(abs(sm$pct[,2] - pc$ci.lower[rows])), max(abs(sm$pct[,5] - pc$ci.upper[rows])),
    max(abs(sm$bc[,2] - bc$ci.lower[rows])), max(abs(sm$bc[,5] - bc$ci.upper[rows])),
    max(abs(sm$se - pc$se[rows])))
"""
with tempfile.NamedTemporaryFile("w", suffix=".R", delete=False) as fh:
    fh.write(code)
o = subprocess.run([find_rscript(), "--vanilla", fh.name], capture_output=True, text=True)
os.unlink(fh.name)
try:
    vals = [float(v) for v in o.stdout.split()]
    for name, v in zip(["percentile lower 2.5%", "percentile upper 97.5%", "bias-corrected lower",
                        "bias-corrected upper", "bootstrap SE"], vals):
        # SE: sample SD (B-1) vs lavaan's population SD (B) differ by a factor sqrt((B-1)/B)
        check(f"max |diff| {name}", v, 0.0, 2e-3 if "SE" in name else 1e-8)
except ValueError:
    print("  BAD could not run the bootstrap comparison:", o.stderr[-500:])
    failures.append("bootstrap comparison")

print("10. Bootstrap run, progress and cancel")
from opensem.engine import Cancelled, run_job  # noqa: E402
import threading  # noqa: E402
job = parse_input(open(os.path.join(EX, "ex5_mediation.inp")).read().replace("5000", "150"))
seen = []
r = run_job(job, EX, progress=lambda a, b: seen.append((a, b)))
ok = r["boot"]["completed"] >= 148 and bool(seen)
print(f"  {'OK ' if ok else 'BAD'} {r['boot']['completed']}/150 draws completed, progress reported {len(seen)} times")
if not ok:
    failures.append("bootstrap run")
txt = format_output(job, r)
for needle in ("TOTAL, TOTAL INDIRECT, SPECIFIC INDIRECT, AND DIRECT EFFECTS", "New/Additional Parameters",
               "CONFIDENCE INTERVALS OF STANDARDIZED TOTAL", "Number of bootstrap draws"):
    ok = needle in txt
    print(f"  {'OK ' if ok else 'BAD'} output has: {needle}")
    if not ok:
        failures.append(needle)
ev = threading.Event()
job = parse_input(open(os.path.join(EX, "ex5_mediation.inp")).read())
try:
    run_job(job, EX, progress=lambda a, b: ev.set() if a >= 50 else None, cancel=ev)
    print("  BAD cancel did not stop the run"); failures.append("cancel")
except Cancelled:
    print("  OK  cancel stops the bootstrap")

print("11. Phase 2 input errors")
for bad, why in [("MODEL: y ON m (b) x;", "last thing"),
                 ("ANALYSIS: ESTIMATOR = MLR; BOOTSTRAP = 100;", "BOOTSTRAP"),
                 ("MODEL INDIRECT: y IND q x;", "Unknown variable"),
                 ("MODEL CONSTRAINT: NEW(z); z = a*zz;", "Unknown parameter"),
                 ("OUTPUT: CINTERVAL(BCBOOTSTRAP);", "requires")]:
    base = "DATA: FILE = mediation.csv;\nVARIABLE: USEV = x m y;\nMODEL: m ON x (a); y ON m x;\n"
    if bad.startswith("ANALYSIS"):
        t = base.replace("MODEL:", bad + "\nMODEL:")
    elif bad.startswith("MODEL:"):
        t = base.replace("y ON m x;", "") + bad.replace("MODEL:", "")
    else:
        t = base + bad
    try:
        parse_input(t)
        print("  BAD no error:", bad); failures.append(bad)
    except MplusSyntaxError as e:
        ok = why in e.message
        print(f"  {'OK ' if ok else 'BAD'} {e.message[:95]}")
        if not ok:
            failures.append(bad)

print("12. TYPE = COMPLEX with CLUSTER (MLR) vs. lavaan by hand")
import pandas as pd  # noqa: E402
hsd = pd.read_csv(os.path.join(EX, "hs.csv"))
hsd["school"] = (hsd["school"] == "Pasteur").astype(int) + 1
tmpc = os.path.join(tempfile.gettempdir(), "hs_cluster.csv")
hsd.to_csv(tmpc, index=False)
job, r = run_input(f"DATA: FILE = {tmpc};\nVARIABLE: USEV = x1-x9; CLUSTER = school;\nANALYSIS: TYPE = COMPLEX;\n"
                   "MODEL: visual BY x1-x3; textual BY x4-x6; speed BY x7-x9;", EX)
ref = direct_lavaan("VISUAL =~ X1+X2+X3\\nTEXTUAL =~ X4+X5+X6\\nSPEED =~ X7+X8+X9", tmpc.replace("\\", "/"),
                    "MLR", "ml", ", cluster='SCHOOL'")
check("chi-square (scaled)", r["fit"]["chisq.scaled"], ref["fit"]["chisq.scaled"], 1e-6)
check("first free loading SE", r["partable"][1]["se"], ref["se"][1], 1e-6)
job2, _ = None, None
_, names = __import__("opensem.mplus_parser", fromlist=["x"]).extract_data_info(
    "DATA: FILE = a.dat;\nVARIABLE: NAMES = id fak\n  A1-A3;\n CLUSTER = fak; FOO = 1;\nANALYSIS: TYPE = COMPLEX;")
check("NAMES read even if input has errors", len(names), 5, 0)

print()
print("ALL TESTS PASSED" if not failures else f"FAILED: {failures}")
sys.exit(1 if failures else 0)
