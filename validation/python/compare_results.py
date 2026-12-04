"""Latentio MLR Validation Suite - runs the independent computation, Latentio and
(if available) Mplus 8.3 outputs, compares them and writes VALIDATION_REPORT.md.

    python validation/python/compare_results.py

Three kinds of evidence for each model in ../mplus/test*.inp:
  1. Python (this folder): independent ML estimation, sandwich standard errors and
     MLR scaling, written from the formulas; no lavaan, no Latentio code.
  2. Latentio: the program itself (parser -> lavaan through R).
  3. Mplus 8.3: the outputs ../mplus/test*.out, if they have been added.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
MPLUS = os.path.join(HERE, "..", "mplus")
EXPECTED = os.path.join(HERE, "..", "expected")
sys.path.insert(0, HERE)

from ml_estimates import fit_ml  # noqa: E402
from mlr_scaling import mlr_fit  # noqa: E402
from models import MODELS  # noqa: E402
from sandwich_se import robust_se  # noqa: E402

FIT_KEYS = [  # (key, label in report, decimals Mplus prints)
    ("npar", "Number of free parameters", 0),
    ("logl", "H0 log-likelihood", 3),
    ("scaling.factor.h0", "H0 scaling correction factor", 4),
    ("unrestricted.logl", "H1 log-likelihood", 3),
    ("scaling.factor.h1", "H1 scaling correction factor", 4),
    ("chisq.scaled", "Chi-square (MLR, scaled)", 3),
    ("df", "Degrees of freedom", 0),
    ("chisq.scaling.factor", "Chi-square scaling correction factor", 4),
    ("rmsea.scaled", "RMSEA", 3),
    ("cfi.scaled", "CFI", 3),
    ("tli.scaled", "TLI", 3),
    ("baseline.chisq.scaled", "Baseline chi-square (scaled)", 3),
]
TOL_LATENTIO = 1e-4      # Latentio vs. independent Python (both full precision)


def tol_mplus(decimals):  # Mplus prints rounded values
    return 0.5 * 10 ** -decimals + 1e-9 if decimals else 0


# ------------------------------------------------------------------ independent
def python_results(name):
    model, data = MODELS[name]()
    theta = fit_ml(model, data)
    se, _, _ = robust_se(model, theta, data)
    fit = mlr_fit(model, theta, data)
    params = [{"op": op, "lhs": a, "rhs": b, "est": float(e), "se": float(s)}
              for (op, a, b), e, s in zip(model.labels(), theta, se)]
    return {"model": name, "n": int(data.shape[0]), "fit": fit, "params": params}


# ------------------------------------------------------------------ Latentio
def latentio_results(name):
    sys.path.insert(0, ROOT)
    from opensem.engine import run_input
    text = open(os.path.join(MPLUS, name + ".inp"), encoding="utf-8").read()
    job, r = run_input(text, MPLUS)
    if r.get("error"):
        raise RuntimeError(f"Latentio failed on {name}: {r['error']}")
    params = [{"op": p["op"], "lhs": p["lhs"], "rhs": p["rhs"], "est": p["est"], "se": p["se"]}
              for p in r["partable"] if p.get("free", 0) > 0]
    return {"fit": r["fit"], "params": params, "lavaan_version": r.get("lavaan_version")}


# ------------------------------------------------------------------ Mplus .out
_NUM = r"(-?\d+\.\d+|-?\d+)"


def parse_mplus_out(path):
    """Fit statistics and MODEL RESULTS (estimate, S.E.) from an Mplus .out file."""
    text = open(path, encoding="utf-8", errors="replace").read()
    fit = {}

    def grab(pattern, key, block=None):
        src = text
        if block:
            i = text.find(block)
            if i < 0:
                return
            src = text[i:i + 1500]
        m = re.search(pattern, src)
        if m:
            fit[key] = float(m.group(1))

    grab(r"Number of Free Parameters\s+" + _NUM, "npar")
    grab(r"H0 Value\s+" + _NUM, "logl")
    grab(r"H0 Scaling Correction Factor\s+" + _NUM, "scaling.factor.h0")
    grab(r"H1 Value\s+" + _NUM, "unrestricted.logl")
    grab(r"H1 Scaling Correction Factor\s+" + _NUM, "scaling.factor.h1")
    grab(r"Value\s+" + _NUM + r"\*?", "chisq.scaled", "Chi-Square Test of Model Fit\n")
    grab(r"Degrees of Freedom\s+" + _NUM, "df", "Chi-Square Test of Model Fit\n")
    grab(r"Scaling Correction Factor\s+" + _NUM, "chisq.scaling.factor", "Chi-Square Test of Model Fit\n")
    grab(r"Estimate\s+" + _NUM, "rmsea.scaled", "RMSEA (Root Mean Square Error Of Approximation)")
    grab(r"CFI\s+" + _NUM, "cfi.scaled", "CFI/TLI")
    grab(r"TLI\s+" + _NUM, "tli.scaled", "CFI/TLI")
    grab(r"Value\s+" + _NUM, "baseline.chisq.scaled", "Chi-Square Test of Model Fit for the Baseline Model")

    params = []
    i = text.find("MODEL RESULTS")
    if i >= 0:
        end = len(text)
        for stop in ("STANDARDIZED MODEL RESULTS", "QUALITY OF NUMERICAL RESULTS", "TECHNICAL 1 OUTPUT",
                     "R-SQUARE", "Beginning Time"):
            j = text.find(stop, i + 10)
            if j > 0:
                end = min(end, j)
        head = None
        for line in text[i:end].splitlines():
            m = re.match(r"^ (\S+)\s+(BY|ON|WITH)\s*$", line)
            if m:
                head = (m.group(2), m.group(1).upper())
                continue
            m = re.match(r"^ (Intercepts|Variances|Residual Variances|Means|Thresholds)\s*$", line)
            if m:
                head = (m.group(1), None)
                continue
            m = re.match(r"^\s{4}(\S+)\s+" + _NUM + r"\s+" + _NUM + r"\s", line)
            if m and head:
                v, est, se = m.group(1).upper(), float(m.group(2)), float(m.group(3))
                kind, lhs = head
                if kind == "BY":
                    params.append({"op": "=~", "lhs": lhs, "rhs": v, "est": est, "se": se})
                elif kind == "ON":
                    params.append({"op": "~", "lhs": lhs, "rhs": v, "est": est, "se": se})
                elif kind == "WITH":
                    params.append({"op": "~~", "lhs": lhs, "rhs": v, "est": est, "se": se})
                elif kind == "Intercepts":
                    params.append({"op": "~1", "lhs": v, "rhs": "", "est": est, "se": se})
                elif kind in ("Variances", "Residual Variances"):
                    params.append({"op": "~~", "lhs": v, "rhs": v, "est": est, "se": se})
    return {"fit": fit, "params": params}


# ------------------------------------------------------------------ comparing
def _index(params):
    out = {}
    for p in params:
        out[(p["op"], p["lhs"], p["rhs"])] = p
        if p["op"] == "~~":
            out[(p["op"], p["rhs"], p["lhs"])] = p
    return out


def compare_params(ref, other, tol_est, tol_se, free_only=True):
    idx = _index(other)
    d_est = d_se = 0.0
    missing = []
    for p in ref:
        q = idx.get((p["op"], p["lhs"], p["rhs"]))
        if q is None:
            missing.append(f"{p['lhs']} {p['op']} {p['rhs']}")
            continue
        d_est = max(d_est, abs(q["est"] - p["est"]))
        d_se = max(d_se, abs(q["se"] - p["se"]))
    ok = not missing and d_est <= tol_est and d_se <= tol_se
    return ok, d_est, d_se, missing


def run(names=("test1", "test2", "test3"), write=True, verbose=True):
    os.makedirs(EXPECTED, exist_ok=True)
    report, all_ok = [], True
    for name in names:
        py = python_results(name)
        if write:
            with open(os.path.join(EXPECTED, name + ".json"), "w", encoding="utf-8") as fh:
                json.dump(py, fh, indent=1)
        lat = latentio_results(name)
        out_path = os.path.join(MPLUS, name + ".out")
        mp = parse_mplus_out(out_path) if os.path.exists(out_path) else None
        title = open(os.path.join(MPLUS, name + ".inp"), encoding="utf-8").readline().split(":", 1)[1].strip()
        rows = []
        for key, label, dec in FIT_KEYS:
            a, b = py["fit"].get(key), lat["fit"].get(key)
            ok_l = a is not None and b is not None and abs(a - b) <= max(TOL_LATENTIO, abs(a) * 1e-7)
            c = mp["fit"].get(key) if mp else None
            ok_m = None if c is None else abs(round(a, dec) - c) <= tol_mplus(dec) * 2 + 1e-12
            rows.append((label, a, b, c, dec, ok_l, ok_m))
            all_ok &= ok_l and ok_m is not False
        okp, de, ds, miss = compare_params(py["params"], lat["params"], TOL_LATENTIO, TOL_LATENTIO)
        all_ok &= okp
        mp_par = None
        if mp and mp["params"]:
            # Mplus prints 3 decimals: allowed difference 0.0005 (+ rounding of the reference)
            mp_par = compare_params(py["params"], mp["params"], 0.00051, 0.00051)
            all_ok &= mp_par[0]
        report.append((name, title, py, lat, mp, rows, (okp, de, ds, miss), mp_par))
        if verbose:
            print(f"{name}: Latentio vs Python {'OK' if okp and all(r[5] for r in rows) else 'DIFFERENT'}"
                  f" (max |d est| {de:.1e}, max |d SE| {ds:.1e})"
                  + ("" if mp is None else f"; Mplus {'OK' if (mp_par or [True])[0] and all(r[6] is not False for r in rows) else 'DIFFERENT'}"))
    if write:
        write_report(report, all_ok)
    return all_ok, report


def _f(v, dec):
    if v is None:
        return "–"
    return f"{v:.{dec}f}" if dec else f"{int(round(v))}"


def write_report(report, all_ok):
    L = ["# Latentio MLR validation report", "",
         f"Generated by `validation/python/compare_results.py` on {dt.date.today().isoformat()}.", "",
         "ESTIMATOR = MLR is checked in three separate parts: the **parameter estimates** (ML), the "
         "**robust standard errors** (sandwich estimator) and the **scaled chi-square** (MLR correction "
         "computed from the H0 and H1 scaling correction factors). The scaling correction factors are "
         "compared, not only the final chi-square.", "",
         "Evidence:", "",
         "1. **Python (independent):** ML estimation, sandwich standard errors and MLR scaling written "
         "from the formulas in `validation/python/` (numpy/scipy only; no lavaan, no Latentio code).",
         "2. **Latentio:** the program itself (Mplus-style input → lavaan).",
         "3. **Mplus 8.3:** outputs of the same inputs (`validation/mplus/test*.out`), when added.", "",
         f"Tolerance Latentio vs. Python: {TOL_LATENTIO:g}. Mplus prints rounded values; a difference is "
         "accepted when it is within the rounding of the printed decimals.", "",
         f"**Overall result: {'PASSED' if all_ok else 'DIFFERENCES FOUND'}**", ""]
    for name, title, py, lat, mp, rows, (okp, de, ds, miss), mp_par in report:
        L += [f"## {name}: {title}", "", f"N = {py['n']}; lavaan {lat.get('lavaan_version') or '?'} in Latentio.", "",
              "| Statistic | Python (independent) | Latentio | Mplus 8.3 | Agreement |",
              "|---|---:|---:|---:|---|"]
        for label, a, b, c, dec, ok_l, ok_m in rows:
            d = max(dec, 4) if dec else 0
            agree = ("✓ Latentio" if ok_l else "✗ Latentio") + ("" if ok_m is None else (" ✓ Mplus" if ok_m else " ✗ Mplus"))
            L.append(f"| {label} | {_f(a, d)} | {_f(b, d)} | {_f(c, dec)} | {agree} |")
        L += ["", f"Parameters ({len(py['params'])} free, incl. intercepts): Latentio vs. Python, largest "
              f"difference in estimates {de:.1e}, in robust standard errors {ds:.1e} "
              f"{'✓' if okp else '✗'}" + (f"; not found in Latentio: {', '.join(miss)}" if miss else "") + "."]
        if mp_par is not None:
            ok, dme, dms, mmiss = mp_par
            L.append(f"Mplus 8.3 vs. Python (3 decimals): largest difference in estimates {dme:.4f}, in standard "
                     f"errors {dms:.4f} {'✓' if ok else '✗'}"
                     + (f"; not found in the Mplus output: {', '.join(mmiss)}" if mmiss else "") + ".")
        elif mp is None:
            L.append("Mplus 8.3: output not added yet (`validation/mplus/" + name + ".out`).")
        L += ["", "<details><summary>Parameter estimates and robust standard errors</summary>", "",
              "| Parameter | Estimate (Python) | Estimate (Latentio) | Robust SE (Python) | Robust SE (Latentio) |",
              "|---|---:|---:|---:|---:|"]
        idx = _index(lat["params"])
        for p in py["params"]:
            q = idx.get((p["op"], p["lhs"], p["rhs"]), {})
            nm = f"{p['lhs']} {p['op']} {p['rhs']}".strip() if p["op"] != "~1" else f"{p['lhs']} (intercept)"
            L.append(f"| {nm} | {p['est']:.6f} | {q.get('est', float('nan')):.6f} | {p['se']:.6f} | "
                     f"{q.get('se', float('nan')):.6f} |")
        L += ["", "</details>", ""]
    L += ["## Formulas", "",
          "- Robust covariance matrix: V = A⁻¹ B A⁻¹, A = observed information (minus the Hessian of the "
          "log-likelihood), B = Σᵢ gᵢ gᵢ′ (case-wise gradients).",
          "- Scaling correction factor of a model with p parameters: c = tr(A⁻¹B) / p (H0: the model; H1: free "
          "means and covariances).",
          "- Chi-square scaling correction factor: cd = (p₁c₁ − p₀c₀) / (p₁ − p₀); scaled chi-square "
          "T = 2(L₁ − L₀) / cd.",
          "- CFI, TLI and RMSEA from the scaled chi-square of the model and of the baseline (independence) model.",
          ""]
    with open(os.path.join(HERE, "..", "VALIDATION_REPORT.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))


if __name__ == "__main__":
    ok, _ = run()
    print("ALL MLR CHECKS PASSED" if ok else "DIFFERENCES FOUND - see validation/VALIDATION_REPORT.md")
    sys.exit(0 if ok else 1)
