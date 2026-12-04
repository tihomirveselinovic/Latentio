"""Validation tests for Latentio.  Run:  python tests/test_opensem.py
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

print("3. Same models: Latentio translation vs. lavaan written by hand")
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
        ok = "THE MODEL ESTIMATION TERMINATED NORMALLY" in txt and (
            "MODEL RESULTS" in txt or "RESULTS FOR EXPLORATORY FACTOR ANALYSIS" in txt)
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

print("13. lavaan R Script tab: the generated script reproduces Latentio's results")
from opensem.rscript import generate_r_script  # noqa: E402
import pandas as pd  # noqa: E402,F811
tmpg = tempfile.mkdtemp()
grp = pd.read_csv(os.path.join(EX, "hs.csv")).drop(columns=["school"]).fillna(-1)
grp.loc[::17, "x2"] = 99
grp.to_csv(os.path.join(tmpg, "hs_noh.dat"), sep=" ", header=False, index=False)
cases = [(open(os.path.join(EX, f + ".inp")).read(), EX, f) for f in
         ("ex1_cfa", "ex2_sem_mlr", "ex3_cfa_categorical", "ex4_mplus_dat")]
cases.append(("DATA: FILE = mediation.csv;\nVARIABLE: USEV = x w m y xw;\n"
              "DEFINE: CENTER x w (GRANDMEAN); xw = x*w;\n"
              "MODEL: m ON x (a1)\n w\n xw (a3);\n y ON m (b)\n x;\n [w] (mw);\n w (vw);\n"
              "MODEL CONSTRAINT: NEW(imm); imm = a3*b;", EX, "define+constraint"))
cases.append(("DATA: FILE = hs_noh.dat;\nVARIABLE: NAMES = id sex ageyr agemo grade x1-x9;\n"
              "USEV = x1-x6 sc; MISSING = x2 (99); GROUPING = sex (1 = boys 2 = girls);\n"
              "DEFINE: sc = MEAN(x7-x9); STANDARDIZE x1 x4;\nANALYSIS: ESTIMATOR = MLR;\n"
              "MODEL: visual BY x1-x3; textual BY x4-x6 (l4-l6); visual ON sc;", tmpg, "groups+missing+dat"))
cases.append(("DATA: FILE = hs.csv;\nVARIABLE: USEV = x1-x6; CLUSTER = grade;\nANALYSIS: TYPE = COMPLEX;\n"
              "MODEL: visual BY x1-x3; textual BY x4-x6;", EX, "complex"))
for text, d, label in cases:
    job = parse_input(text)
    _, r = run_input(text, d)
    script = generate_r_script(job, d, label, r.get("lavaan_version"))
    out_csv = os.path.join(tmpg, "pt.csv").replace("\\", "/")
    rfile = os.path.join(tmpg, "s.R")
    with open(rfile, "w", encoding="utf-8") as fh:
        fh.write(script + f'\nwrite.csv(parTable(fit)[, c("est", "se")], "{out_csv}", row.names = FALSE)\n')
    pr = subprocess.run([find_rscript(), "--vanilla", rfile], capture_output=True, text=True)
    if pr.returncode != 0:
        print(f"  BAD {label}: the R script failed\n{pr.stderr[-800:]}")
        failures.append("R script " + label)
        continue
    pt = pd.read_csv(out_csv)
    lt = pd.DataFrame(r["partable"])
    same_rows = len(pt) == len(lt)
    dmax = max((pt["est"] - lt["est"]).abs().max(), (pt["se"].fillna(0) - lt["se"].fillna(0)).abs().max()) \
        if same_rows else 1.0
    check(f"R script: {label}", dmax, 0.0, 1e-6)

print("14. EFA (TYPE = EFA 1 4, GEOMIN) vs. lavaan::efa by hand")
job, r = run_input(open(os.path.join(EX, "ex7_efa.inp")).read(), EX)
efa = r["efa"]
code = """
suppressPackageStartupMessages(library(lavaan))
d <- read.csv('%s'); names(d) <- toupper(names(d)); d <- d[, paste0('X', 1:9)]
set.seed(12345)
f <- efa(data = d, nfactors = 3, rotation = 'geomin', rotation.args = list(geomin.epsilon = 0.001),
         mimic = 'Mplus', missing = 'ml', output = 'lavaan')
s <- standardizedSolution(f)
cat(jsonlite::toJSON(list(chisq = fitMeasures(f, 'chisq'), l = s$est.std[s$op == '=~'],
    eig = eigen(cov2cor(lavInspect(f, 'sampstat')$cov))$values), digits = NA, auto_unbox = TRUE))
""" % os.path.join(EX, "hs.csv").replace("\\", "/")
with tempfile.NamedTemporaryFile("w", suffix=".R", delete=False) as fh:
    fh.write(code)
ref = json.loads(subprocess.run([find_rscript(), "--vanilla", fh.name], capture_output=True, text=True).stdout)
sol3 = [s_ for s_ in efa["solutions"] if s_["nfactors"] == 3][0]
mine = [sol3["loadings"][i][j] for j in range(3) for i in range(9)]
check("EFA 3-factor chi-square", sol3["fit"]["chisq"], ref["chisq"], 1e-6)
check("EFA 3-factor chi-square (known)", sol3["fit"]["chisq"], 22.897, 0.001)
check("EFA max loading difference", max(abs(a - b) for a, b in zip(mine, ref["l"])), 0.0, 1e-6)
check("EFA first eigenvalue", efa["eigen"][0], ref["eig"][0], 1e-9)
check("EFA x7 loading on factor 1", sol3["loadings"][6][0], -0.255, 0.001)
check("parallel analysis: factors", efa["parallel"]["suggested"], 3, 0)
check("KMO", efa["kmo"]["overall"], 0.752, 0.001)
check("Bartlett chi-square", efa["bartlett"]["chisq"], 904.097, 0.001)
out = format_output(job, r)
for needle in ("EIGENVALUES FOR SAMPLE CORRELATION MATRIX", "EXPLORATORY FACTOR ANALYSIS WITH 4 FACTOR(S):",
               "GEOMIN ROTATED LOADINGS (* significant at 5% level)", "PARALLEL ANALYSIS",
               "3-factor against 4-factor"):
    if needle not in out:
        print("  BAD output lacks", needle); failures.append(needle)
print("  OK  EFA output sections present")

print("15. EFA input errors and options")
base = "DATA: FILE = hs.csv;\nVARIABLE: USEV = x1-x6;\nANALYSIS: "
for bad, why in (("TYPE = EFA 3;", "smallest and the largest"), ("TYPE = EFA 1 5;", "not identified"),
                 ("TYPE = EFA 1 2; ROTATION = FOO;", "not supported"),
                 ("TYPE = EFA 1 2; ROTATION = PROMAX (ORTHOGONAL);", "cannot be ORTHOGONAL"),
                 ("TYPE = EFA 1 2; ROTATION = GEOMIN (0.5);", "at most 0.01"),
                 ("TYPE = EFA 1 2;\nMODEL: f BY x1-x3;", "does not use a MODEL"),
                 ("ROTATION = GEOMIN;\nMODEL: f BY x1-x3;", "only with TYPE = EFA"),
                 ("TYPE = EFA 1 2; SPLITHALF = 3;", "SPLITHALF = 1"),
                 ("TYPE = EFA 1 2;\nAGEYR AGEMO GRADE X3", "looks like a list of variable names")):
    try:
        parse_input(base + bad)
        print("  BAD no error:", bad); failures.append(bad)
    except MplusSyntaxError as e:
        ok = why in e.message
        print(f"  {'OK ' if ok else 'BAD'} {e.message[:95]}")
        if not ok:
            failures.append(bad)
from opensem.engine import split_half_rows  # noqa: E402
h1, h2 = split_half_rows(301, 1, 12345), split_half_rows(301, 2, 12345)
check("SPLITHALF halves are disjoint", len(set(h1) & set(h2)), 0, 0)
check("SPLITHALF halves cover all cases", len(h1) + len(h2), 301, 0)
check("SPLITHALF is repeatable", int(h1 == split_half_rows(301, 1, 12345)), 1, 0)

print("16. Suggested CFA from the EFA (nothing runs automatically)")
from opensem.efa_to_cfa import EXCLUDE, build_cfa_input, factor_warnings, suggest  # noqa: E402
sg = suggest(["A", "B", "C", "D"], [[.7, .1], [.5, .45], [.2, .3], [-.6, .0]], .40)
check("item to largest loading", sg[0].factor, 0, 0)
check("cross-loading flagged", int("cross-loading" in " ".join(sg[1].notes)), 1, 0)
check("item below threshold left out", int(sg[2].factor == EXCLUDE), 1, 0)
check("negative loading flagged", int("negative" in " ".join(sg[3].notes)), 1, 0)
check("warning for factor without items", len(factor_warnings(sg, ["F1", "F2"])), 1, 0)
check("warning for factor with < 3 items", len(factor_warnings(suggest(["A", "B"], [[.7, .1], [.1, .6]]),
                                                               ["F1", "F2"])), 2, 0)
names = ["VISUAL", "TEXTUAL", "SPEED"]
sg = suggest(job.model_vars, sol3["loadings"], .40, names)
cfa_text = build_cfa_input(job, open(os.path.join(EX, "ex7_efa.inp")).read(), "ex7_efa.inp", 3, sg, names, .40,
                           False)
cjob, cr = run_input(cfa_text, EX)
check("suggested CFA runs: chi-square", cr["fit"]["chisq"], 85.306, 0.001)  # = the classic 3-factor CFA
half_text = build_cfa_input(parse_input(open(os.path.join(EX, "ex7_efa.inp")).read().replace(
    "! SPLITHALF = 1;", "SPLITHALF = 1;")), "", "x", 3, sg, names, .40, True)
check("CFA on the other half", int("SPLITHALF = 2 (12345)" in half_text), 1, 0)

print("17. lavaan R Script for an EFA and for SPLITHALF reproduces Latentio")
for text, label in ((open(os.path.join(EX, "ex7_efa.inp")).read(), "EFA"),
                    (half_text.replace("DATA:", "DATA: FILE = hs.csv;", 1) if "FILE" not in half_text else half_text,
                     "CFA on half 2")):
    job_, r_ = run_input(text, EX)
    script = generate_r_script(job_, EX, label)
    out_json = os.path.join(tmpg, "o.json").replace("\\", "/")
    if job_.efa:
        script += ('\nll <- unlist(lapply(fits, function(f) { s <- standardizedSolution(f); s$est.std[s$op == "=~"] }))'
                   f'\nwriteLines(jsonlite::toJSON(list(x = unname(ll)), digits = NA), "{out_json}")\n')
        mine = [s_["loadings"][i][j] if isinstance(s_["loadings"][i], list) else s_["loadings"][i]
                for s_ in r_["efa"]["solutions"] for j in range(s_["nfactors"]) for i in range(9)]
    else:
        script += f'\nwriteLines(jsonlite::toJSON(list(x = parTable(fit)$est), digits = NA), "{out_json}")\n'
        mine = [row["est"] for row in r_["partable"]]
    rfile = os.path.join(tmpg, "e.R")
    with open(rfile, "w", encoding="utf-8") as fh:
        fh.write(script)
    pr = subprocess.run([find_rscript(), "--vanilla", rfile], capture_output=True, text=True)
    if pr.returncode != 0:
        print(f"  BAD {label}: R script failed\n{pr.stderr[-800:]}"); failures.append(label); continue
    theirs = json.load(open(out_json))["x"]
    check(f"R script: {label}", max(abs(a - b) for a, b in zip(mine, theirs)) if len(mine) == len(theirs) else 1, 0, 1e-6)

print("18. MLR: independent computation (Python, no lavaan) of estimates, sandwich SEs and MLR scaling")
sys.path.insert(0, os.path.join(HERE, "..", "validation", "python"))
import compare_results  # noqa: E402
mlr_ok, mlr_report = compare_results.run(write=False, verbose=False)
for name, title, py_, lat_, mp_, rows, (okp, de, ds, miss), mp_par in mlr_report:
    bad = [r[0] for r in rows if not r[5]]
    print(f"  {'OK ' if okp and not bad else 'BAD'} {name}: estimates max diff {de:.1e}, robust SE max diff {ds:.1e}, "
          f"H0/H1 scaling factors, scaled chi-square, CFI/TLI/RMSEA" + (f" - differ: {bad}" if bad else ""))
    if mp_ is not None:
        print(f"  {'OK ' if (mp_par or [True])[0] and all(r[6] is not False for r in rows) else 'BAD'} {name}: Mplus 8.3")
if not mlr_ok:
    failures.append("MLR validation")

print()
print("ALL TESTS PASSED" if not failures else f"FAILED: {failures}")
sys.exit(1 if failures else 0)
