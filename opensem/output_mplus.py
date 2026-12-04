"""Formats results as text in the layout of an Mplus output (.out) file.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import datetime as _dt
import math
import re

from . import APP_NAME, AUTHOR, __version__
from .mplus_parser import Job

Z = {0.99: 2.5758293035489, 0.95: 1.959963984540054, 0.90: 1.6448536269514722}
SCALED = {"MLR", "MLM", "MLMV", "WLSM", "WLSMV", "ULSMV", "MLF"}
SKIP_OPS = {"==", "<", ">", ":=", "~*~"}


# ----------------------------------------------------------------- number helpers

def _num(x):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def _f(x, d=3, w=11):
    x = _num(x)
    if x is None:
        return f"{'999.000':>{w}}" if d == 3 else f"{'999':>{w}}"
    return f"{x:>{w}.{d}f}"


def _pnorm2(z):
    return math.erfc(abs(z) / math.sqrt(2.0))


def _est_cols(est, se, fixed: bool):
    """Estimate, S.E., Est./S.E., P-Value as Mplus prints them."""
    est = _num(est)
    se = _num(se)
    if fixed or se is None or se <= 0:
        return f"{_f(est)}{_f(0.0 if fixed else se)}{_f(None)}{_f(None)}"
    z = est / se
    return f"{_f(est)}{_f(se)}{_f(z)}{_f(_pnorm2(z))}"


def _fit_line(label, value, dec=3, star=""):
    v = _num(value)
    if v is None:
        s = "n/a"
    elif dec == 0:
        s = f"{int(round(v))}"
    else:
        s = f"{v:.{dec}f}"
    return f"          {label:<28}{s + star:>13}" if star else f"          {label:<28}{s:>12}"


def _aslist(x):
    """R/JSON returns a single value instead of a one-element list; normalise to a list."""
    if x is None:
        return []
    return list(x) if isinstance(x, (list, tuple)) else [x]


def _var_block(names, per_line=6, indent="   "):
    lines = []
    for i in range(0, len(names), per_line):
        lines.append(indent + "".join(f"{n:<12}" for n in names[i:i + per_line]).rstrip())
    return lines


def _kv(label, value):
    return f"{label:<56}{value:>10}"


# ----------------------------------------------------------------- formatter

class MplusFormatter:
    def __init__(self, job: Job, result: dict, input_name: str = ""):
        self.job = job
        self.r = result
        self.input_name = input_name
        all_pt = [dict(row, _i=i) for i, row in enumerate(result.get("partable") or [])]
        self.pt = [row for row in all_pt if row["op"] not in SKIP_OPS]
        self.defined = {row["lhs"]: row for row in all_pt if row["op"] == ":="}
        self.boot = result.get("boot")
        self.std = {}
        for key in ("std_all", "std_lv", "std_nox"):
            rows = [dict(r, _i=i) for i, r in enumerate(result.get(key) or [])]
            self.std[key] = ({(r["lhs"], r["op"], r["rhs"], int(r.get("group") or 1)): r for r in rows},
                             {r["lhs"]: r for r in rows if r["op"] == ":="})
        self.ngroups = int(result.get("ngroups") or 1)
        self.groups = _aslist(result.get("group_labels"))
        names = result.get("names") or {}
        self.lv = _aslist(names.get("lv"))
        self.ov_ord = _aslist(names.get("ov_ord"))
        self.ov_x = _aslist(names.get("ov_x"))
        self.ov_nox = _aslist(names.get("ov_nox"))
        self.dependent = set()
        for row in self.pt:
            if row["op"] == "=~":
                self.dependent.add(row["rhs"])
            elif row["op"] == "~":
                self.dependent.add(row["lhs"])
        self.width = max([12] + [len(n) + 2 for n in self.lv + self.ov_nox + self.ov_x + list(job.new_params)])
        if job.effects:
            self.width = max(self.width, 14)

    # -- value helpers ---------------------------------------------------
    def _boot_part(self, kind):
        if not self.boot:
            return None
        return self.boot.get("est" if kind is None else kind)

    def _se(self, row, kind=None):
        """Standard error: bootstrap SE when bootstrap was run, otherwise the analytic one."""
        part = self._boot_part(kind)
        if part is not None and part.get("se") is not None:
            return part["se"][row["_i"]]
        return row.get("se")

    def _std_row(self, kind, r, g):
        keyed, by_name = self.std.get(kind, ({}, {}))
        if r["op"] == ":=":
            return by_name.get(r["lhs"])
        return keyed.get((r["lhs"], r["op"], r["rhs"], g))

    def _ci7(self, est, se, row_i=None, kind=None):
        """Seven CI values: Lower .5%, 2.5%, 5%, Estimate, Upper 5%, 2.5%, .5%."""
        est = _num(est)
        ctype = self.job.ci_type
        part = self._boot_part(kind)
        if ctype in ("BOOTSTRAP", "BCBOOTSTRAP") and part is not None and row_i is not None:
            q = part["pct" if ctype == "BOOTSTRAP" else "bc"][row_i]
            if q and all(_num(v) is not None for v in q):
                return [q[0], q[1], q[2], est, q[3], q[4], q[5]]
        se = _num(se) or 0.0
        e = est or 0.0
        return [e - Z[0.99] * se, e - Z[0.95] * se, e - Z[0.90] * se, est,
                e + Z[0.90] * se, e + Z[0.95] * se, e + Z[0.99] * se]

    # -- main -----------------------------------------------------------
    def render(self) -> str:
        out: list[str] = []
        out += self.header()
        out += self.input_section()
        if self.r.get("error") and not self.r.get("partable"):
            out += self.error_section()
            out += self.footer()
            return "\n".join(out) + "\n"
        out += self.summary()
        if self.r.get("sampstat"):
            out += self.sample_statistics()
        out += self.termination()
        if self.r.get("converged"):
            out += self.fit_section()
            out += self.model_results("MODEL RESULTS", None)
            std = "STANDARDIZED" in self.job.output
            if std:
                out += self.standardized()
                out += self.rsquare()
            if self.job.effects:
                out += self.effects("TOTAL, TOTAL INDIRECT, SPECIFIC INDIRECT, AND DIRECT EFFECTS", None)
                if std:
                    out += ["", "STANDARDIZED TOTAL, TOTAL INDIRECT, SPECIFIC INDIRECT, AND DIRECT EFFECTS", ""]
                    for title, kind in self._std_kinds():
                        out += self.effects(title, kind, heading=False)
            if self.job.ci_type:
                out += self.confidence_intervals()
                if std:
                    out += self.confidence_intervals("std_all")
                if self.job.effects:
                    out += self.effects("CONFIDENCE INTERVALS OF TOTAL, TOTAL INDIRECT, SPECIFIC INDIRECT, "
                                        "AND DIRECT EFFECTS", None, ci=True)
                    if std:
                        out += self.effects("CONFIDENCE INTERVALS OF STANDARDIZED TOTAL, TOTAL INDIRECT, "
                                            "SPECIFIC INDIRECT, AND DIRECT EFFECTS", "std_all", ci=True)
            if "MODINDICES" in self.job.output:
                out += self.modindices()
        out += self.footer()
        return "\n".join(out) + "\n"

    # -- sections -------------------------------------------------------
    def header(self):
        now = _dt.datetime.now().strftime("%m/%d/%Y  %I:%M %p")
        lines = [f"{APP_NAME} VERSION {__version__}",
                  "Free structural equation modeling with Mplus-style syntax",
                 f"Author: {AUTHOR}"]
        if self.r.get("lavaan_version"):
            lines.append(f"Computation engine: lavaan {self.r['lavaan_version']} (R {self.r.get('r_version', '?')})")
        return lines + [now, "", ""]

    def input_section(self):
        lines = ["INPUT INSTRUCTIONS", ""]
        lines += ["  " + l.rstrip() for l in self.job.input_text.strip("\n").splitlines()]
        lines += ["", "", "", "INPUT READING TERMINATED NORMALLY", ""]
        for n in self.job.notes:
            lines.append(f"*** NOTE: {n}")
        if self.job.notes:
            lines.append("")
        lines += ["", ""]
        if self.job.title:
            lines += [self.job.title, "", ""]
        return lines

    def error_section(self):
        return ["*** ERROR", "  " + str(self.r.get("error")).replace("\n", "\n  "), "",
                "THE MODEL ESTIMATION DID NOT TERMINATE NORMALLY.", ""]

    def summary(self):
        dep = [v for v in self.ov_nox]
        dep_cont = [v for v in dep if v not in self.ov_ord]
        dep_cat = [v for v in dep if v in self.ov_ord]
        lines = ["SUMMARY OF ANALYSIS", "",
                 _kv("Number of groups", self.ngroups)]
        nobs = _aslist(self.r.get("nobs"))
        if self.ngroups == 1:
            lines.append(_kv("Number of observations", nobs[0] if nobs else "?"))
        else:
            lines.append("Number of observations")
            for g, n in zip(self.groups, nobs):
                lines.append(_kv(f"   Group {g}", n))
            lines.append(_kv("   Total sample size", self.r.get("ntotal")))
        lines += ["", _kv("Number of dependent variables", len(dep)),
                  _kv("Number of independent variables", len(self.ov_x)),
                  _kv("Number of continuous latent variables", len(self.lv)), ""]
        if dep:
            lines.append("Observed dependent variables")
            lines.append("")
            if dep_cont:
                lines += ["  Continuous"] + _var_block(dep_cont)
            if dep_cat:
                lines += ["", "  Binary and ordered categorical (ordinal)"] + _var_block(dep_cat)
            lines.append("")
        if self.ov_x:
            lines += ["Observed independent variables"] + _var_block(self.ov_x) + [""]
        if self.lv:
            lines += ["Continuous latent variables"] + _var_block(self.lv) + [""]
        if self.job.grouping or self.job.cluster:
            lines += ["Variables with special functions", ""]
            if self.job.grouping:
                lines.append(f"  Grouping variable     {self.job.grouping}")
            if self.job.cluster:
                lines.append(f"  Cluster variable      {self.job.cluster}")
            lines.append("")
        est = self.r.get("estimator", self.job.resolved_estimator())
        lines.append(_kv("Estimator", self.job.resolved_estimator()))
        miss = self.r.get("missing")
        if miss:
            mtxt = {"ml": "FIML", "ml.x": "FIML", "listwise": "LISTWISE", "pairwise": "PAIRWISE"}.get(miss, miss)
            lines.append(_kv("Missing data handling", mtxt))
        it = self.r.get("iterations")
        if it is not None:
            lines.append(_kv("Number of iterations", it))
        if self.boot:
            lines += ["Number of bootstrap draws",
                      _kv("    Requested", self.boot.get("requested")),
                      _kv("    Completed", self.boot.get("completed")),
                      _kv("Processor cores used for bootstrap", self.boot.get("cores"))]
        if self.job.cluster:
            lines.append(_kv("Type of analysis", "COMPLEX"))
        lines += ["", "Input data file(s)", f"  {self.job.data_file}", ""]
        if self.r.get("nclusters"):
            lines += ["", "SUMMARY OF DATA FOR THE CLUSTER VARIABLE", "",
                      f"     Number of clusters{self.r['nclusters']:>27}", ""]
        pats = self.r.get("missing_patterns")
        if pats is not None:
            if not isinstance(pats, list):
                pats = [pats]
            lines += ["", "SUMMARY OF DATA", ""]
            if self.ngroups == 1:
                lines.append(f"     Number of missing data patterns{pats[0]:>14}")
            else:
                for g, p in zip(self.groups, pats):
                    lines += [f"     Group {g}", f"     Number of missing data patterns{p:>14}", ""]
            lines.append("")
        dropped = self.r.get("data_rows", 0) - (self.r.get("ntotal") or 0)
        if dropped > 0:
            lines += [f"*** WARNING", f"  Data set contains cases with missing on all variables or on x-variables.",
                      f"  These cases were not included in the analysis.",
                      f"  Number of cases with missing on all variables or x-variables:  {dropped}", ""]
        lines.append("")
        return lines

    def _matrix(self, title, m, lower=True):
        if not m or not m.get("names"):
            return []
        names = m["names"]
        vals = m["values"]
        lines = [f"           {title}"]
        is_vec = vals and not isinstance(vals[0], list)
        for start in range(0, len(names), 5):
            cols = names[start:start + 5]
            lines.append("              " + "".join(f"{c:<14}" for c in cols).rstrip())
            lines.append("              " + "".join(f"{'________':<14}" for _ in cols).rstrip())
            if is_vec:
                lines.append("    " + " " * 6 + "".join(f"{_num(vals[start + k]) or 0:>14.3f}" for k in range(len(cols))))
            else:
                for i, rn in enumerate(names):
                    if lower and i < start:
                        continue
                    row = []
                    for k, _ in enumerate(cols):
                        j = start + k
                        if lower and j > i:
                            break
                        row.append(f"{_num(vals[i][j]) or 0:>14.3f}")
                    lines.append(f" {rn:<9}" + "".join(row))
            lines.append("")
        return lines

    def sample_statistics(self):
        lines = ["", "SAMPLE STATISTICS", "", ""]
        for gi, ss in enumerate(self.r["sampstat"]):
            if self.ngroups > 1:
                lines += [f"     FOR GROUP {self.groups[gi]}", ""]
            lines += ["     ESTIMATED SAMPLE STATISTICS", ""]
            if ss.get("mean"):
                lines += self._matrix("Means", ss["mean"])
            if ss.get("th"):
                lines += self._matrix("Thresholds", ss["th"])
            lines += self._matrix("Covariances" if not self.ov_ord else "Correlations", ss["cov"])
            if not self.ov_ord and ss.get("cor"):
                lines += self._matrix("Correlations", ss["cor"])
        return lines

    def termination(self):
        lines = []
        warnings = self.r.get("warnings") or []
        if isinstance(warnings, str):
            warnings = [warnings]
        npar = _num((self.r.get("fit") or {}).get("npar"))
        ncl = self.r.get("nclusters")
        few_clusters = bool(self.job.cluster and ncl and npar and npar > ncl - 1)
        if self.job.cluster and self.ov_ord and not self.r.get("error"):
            lines += ["*** NOTE: TYPE = COMPLEX with CATEGORICAL variables (WLSMV).",
                      "  Latentio (lavaan) corrects the standard errors and the chi-square test for",
                      "  clustering, but the parameter estimates are the same as without clustering.",
                      "  Mplus also uses the clustering when it computes the estimates, so estimates",
                      "  (and fit statistics) can differ from Mplus for this type of model.",
                      "  Without TYPE = COMPLEX, Latentio and Mplus give the same estimates.", ""]
        if few_clusters:
            lines += ["*** WARNING",
                      f"  The model has {int(npar)} free parameters but the data have only {ncl} clusters.",
                      "  With fewer clusters than parameters, the cluster-corrected standard errors and",
                      "  chi-square test (TYPE = COMPLEX) may not be trustworthy. Mplus gives a similar",
                      "  warning in this situation. Consider a smaller model, a two-level model, or",
                      "  checking that the conclusions hold without TYPE = COMPLEX.", ""]
        for w in warnings:
            w = w.replace("lavaan->", "").replace("lavaan WARNING:", "").strip()
            w = " ".join(w.split())
            if few_clusters and "not appear to be positive definite" in w:
                lines += ["*** NOTE: The covariance matrix of the estimates is not positive definite.",
                          "  Here this is expected: with cluster-corrected standard errors it can have at",
                          "  most (number of clusters - 1) independent directions, fewer than the number",
                          "  of parameters (see the warning above). It does not by itself mean that the",
                          "  model is not identified.", ""]
                continue
            m = re.search(r"exogenous variable\(s\): \[([^\]]*)\]", w)
            if m and "treated as random" in w:
                lines += [f"*** NOTE: {m.group(1)} is modeled as a random variable because its mean or variance",
                          "  is mentioned in MODEL (the same as in Mplus).", ""]
                continue
            lines += ["*** WARNING", "  " + w.replace("\n", "\n  "), ""]
        if self.r.get("error"):
            lines += self.error_section()
        elif self.r.get("converged"):
            lines += ["", "THE MODEL ESTIMATION TERMINATED NORMALLY", "", ""]
        else:
            lines += ["", "THE MODEL ESTIMATION DID NOT TERMINATE NORMALLY DUE TO NON-CONVERGENCE.",
                      "CHANGE YOUR MODEL AND/OR STARTING VALUES.", "", ""]
        return lines

    def fit_section(self):
        f = self.r.get("fit") or {}
        est = self.job.resolved_estimator()
        scaled = est in SCALED and f.get("chisq.scaled") is not None
        sfx = ".scaled" if scaled else ""
        star = "*" if scaled else ""
        lines = ["", "", "MODEL FIT INFORMATION", "", _fit_line("Number of Free Parameters", f.get("npar"), 0), ""]
        if f.get("logl") is not None:
            lines += ["Loglikelihood", "", _fit_line("H0 Value", f.get("logl"))]
            if est == "MLR" and f.get("scaling.factor.h0") is not None:
                lines += [_fit_line("H0 Scaling Correction Factor", f.get("scaling.factor.h0"), 4), "            for MLR"]
            lines.append(_fit_line("H1 Value", f.get("unrestricted.logl")))
            if est == "MLR" and f.get("scaling.factor.h1") is not None:
                lines += [_fit_line("H1 Scaling Correction Factor", f.get("scaling.factor.h1"), 4), "            for MLR"]
            lines += ["", "Information Criteria", "",
                      _fit_line("Akaike (AIC)", f.get("aic")),
                      _fit_line("Bayesian (BIC)", f.get("bic")),
                      _fit_line("Sample-Size Adjusted BIC", f.get("bic2")),
                      "            (n* = (n + 2) / 24)", ""]
        lines += ["Chi-Square Test of Model Fit", "",
                  _fit_line("Value", f.get("chisq" + sfx), 3, star),
                  _fit_line("Degrees of Freedom", f.get("df" + sfx) if scaled else f.get("df"), 0),
                  _fit_line("P-Value", f.get("pvalue" + sfx), 4)]
        if scaled and f.get("chisq.scaling.factor") is not None:
            lines += [_fit_line("Scaling Correction Factor", f.get("chisq.scaling.factor"), 4), f"            for {est}"]
        if scaled:
            lines += ["", f"*   The chi-square value for MLM, MLMV, MLR, ULSMV, WLSM and WLSMV cannot be used",
                      "    for chi-square difference testing in the regular way."]
        lines += ["", "RMSEA (Root Mean Square Error Of Approximation)", "",
                  _fit_line("Estimate", f.get("rmsea" + sfx))]
        lo, hi = _num(f.get("rmsea.ci.lower" + sfx)), _num(f.get("rmsea.ci.upper" + sfx))
        ci = f"{lo:.3f}  {hi:.3f}" if lo is not None and hi is not None else "n/a"
        lines.append(f"          {'90 Percent C.I.':<28}{ci:>12}")
        if f.get("rmsea.pvalue" + sfx) is not None:
            lines.append(_fit_line("Probability RMSEA <= .05", f.get("rmsea.pvalue" + sfx)))
        lines += ["", "CFI/TLI", "", _fit_line("CFI", f.get("cfi" + sfx)), _fit_line("TLI", f.get("tli" + sfx)), "",
                  "Chi-Square Test of Model Fit for the Baseline Model", "",
                  _fit_line("Value", f.get("baseline.chisq" + sfx)),
                  _fit_line("Degrees of Freedom", f.get("baseline.df" + sfx) if scaled else f.get("baseline.df"), 0),
                  _fit_line("P-Value", f.get("baseline.pvalue" + sfx), 4), "",
                  "SRMR (Standardized Root Mean Square Residual)", "",
                  _fit_line("Value", f.get("srmr")), ""]
        if est in ("WLSMV", "WLSM", "WLS", "ULSMV") and f.get("wrmr") is not None:
            lines += ["WRMR (Weighted Root Mean Square Residual)", "", _fit_line("Value", f.get("wrmr")), ""]
        lines.append("")
        return lines

    # -- parameter tables ----------------------------------------------
    def _group_rows(self, g):
        return [row for row in self.pt if int(row.get("group") or 1) == g]

    def _sections(self, g, std=False):
        """[(section heading or None, [(header line, [rows])])] in Mplus order."""
        rows = self._group_rows(g)
        lv = self.lv
        out = []
        by = {}
        for r in rows:
            if r["op"] == "=~":
                by.setdefault(r["lhs"], []).append(r)
        for f in lv:
            if f in by:
                out.append((f" {f:<8} BY", by[f]))
        on = {}
        for r in rows:
            if r["op"] == "~":
                on.setdefault(r["lhs"], []).append(r)
        for y, rr in on.items():
            out.append((f" {y:<8} ON", rr))
        wi = {}
        for r in rows:
            if r["op"] == "~~" and r["lhs"] != r["rhs"] and not r.get("exo"):
                head, item = (r["lhs"], r["rhs"]) if r.get("user") == 1 else (r["rhs"], r["lhs"])
                wi.setdefault(head, []).append(dict(r, _item=item))
        for h, rr in wi.items():
            out.append((f" {h:<8} WITH", rr))
        blocks = [(head, rr, None) for head, rr in out]
        means, intercepts, ths, var, resvar = [], [], [], [], []
        for r in rows:
            if r.get("exo"):
                continue
            if r["op"] == "~1":
                if r["lhs"] in self.ov_ord and not r["free"]:
                    continue
                is_lv = r["lhs"] in lv
                if is_lv and self.ngroups == 1 and not r["free"] and abs(_num(r["est"]) or 0) < 1e-12:
                    continue
                (intercepts if r["lhs"] in self.dependent else means).append(r)
            elif r["op"] == "|":
                ths.append(dict(r, _item=f"{r['lhs']}${r['rhs'].lstrip('t')}"))
            elif r["op"] == "~~" and r["lhs"] == r["rhs"]:
                if r["lhs"] in self.ov_ord and not r["free"] and not std:
                    continue
                (resvar if r["lhs"] in self.dependent else var).append(r)
        for name, rr in (("Means", means), ("Intercepts", intercepts), ("Thresholds", ths),
                         ("Variances", var), ("Residual Variances", resvar)):
            if rr:
                blocks.append((f" {name}", rr, name))
        if not std and g == 1:
            new = [self.defined[n] for n in self.job.new_params if n in self.defined]
            if new:
                blocks.append((" New/Additional Parameters", new, "New"))
        return blocks

    def _table_header(self):
        w = self.width
        return [" " * (w + 4) + f"{'':>33}{'Two-Tailed':>11}",
                " " * (w + 4) + f"{'Estimate':>11}{'S.E.':>11}{'Est./S.E.':>11}{'P-Value':>11}", ""]

    def _item(self, r, kind):
        if "_item" in r:
            return r["_item"]
        if r["op"] == ":=":
            return r["lhs"]
        if r["op"] in ("~1", "~~") and r["lhs"] == r.get("rhs", r["lhs"]) or r["op"] == "~1":
            return r["lhs"]
        return r["rhs"]

    def model_results(self, title, std_key):
        lines = ["", title, ""]
        for g in range(1, self.ngroups + 1):
            if self.ngroups > 1:
                lines += [f"Group {self.groups[g - 1]}", ""]
            if g == 1:
                lines += self._table_header()
            for head, rows, _ in self._sections(g, std=std_key is not None):
                body = []
                for r in rows:
                    item = self._item(r, head)
                    if std_key is None:
                        fixed = not r["free"] and r["op"] != ":="
                        cols = _est_cols(r["est"], 0.0 if fixed else self._se(r), fixed=fixed)
                    else:
                        s_ = self._std_row(std_key, r, g)
                        if s_ is None:
                            continue
                        cols = _est_cols(s_.get("est.std"), self._se(s_, std_key), fixed=False)
                    body.append(f"    {item:<{self.width}}{cols}")
                if body:
                    lines += [head] + body + [""]
            lines.append("")
        return lines

    def _std_kinds(self):
        """Standardizations to print: all (STANDARDIZED) or the ones asked for (STDYX, STDY, STD)."""
        want = {k.upper() for k in re.split(r"[\s,]+", self.job.output.get("STANDARDIZED", "")) if k}
        kinds = [("STDYX Standardization", "std_all")]
        if self.ov_x:
            kinds.append(("STDY Standardization", "std_nox"))
        if self.lv:
            kinds.append(("STD Standardization", "std_lv"))
        if want:
            kinds = [k for k in kinds if k[0].split()[0] in want] or kinds[:1]
        return kinds

    def standardized(self):
        lines = ["", "STANDARDIZED MODEL RESULTS", ""]
        for title, kind in self._std_kinds():
            lines += self.model_results(title, kind)[1:]
        return lines

    def rsquare(self):
        std = self.std["std_all"][0]
        r2list = _aslist(self.r.get("r2"))
        lines = ["", "R-SQUARE", ""]
        for g in range(1, self.ngroups + 1):
            if self.ngroups > 1:
                lines += [f"Group {self.groups[g - 1]}", ""]
            r2g = r2list[g - 1] if g - 1 < len(r2list) else {}
            for kind, names in (("Observed", [v for v in self.ov_nox if v in self.dependent]),
                                ("Latent", [v for v in self.lv if v in self.dependent])):
                names = [n for n in names if n in r2g]
                if not names:
                    continue
                lines += [f"    {kind:<{self.width}}{'':>33}{'Two-Tailed':>11}",
                          f"    {'Variable':<{self.width}}{'Estimate':>11}{'S.E.':>11}{'Est./S.E.':>11}{'P-Value':>11}"]
                for n in names:
                    est = _num(r2g.get(n))
                    s = std.get((n, "~~", n, g))
                    se = _num(self._se(s, "std_all")) if s else None
                    lines.append(f"    {n:<{self.width}}{_est_cols(est, se, fixed=False)}")
                lines.append("")
        return lines

    def _ci_header(self):
        return [" " * (self.width + 4) + "".join(f"{h:>11}" for h in
                ("Lower .5%", "Lower 2.5%", "Lower 5%", "Estimate", "Upper 5%", "Upper 2.5%", "Upper .5%")), ""]

    def confidence_intervals(self, std_key=None):
        title = "CONFIDENCE INTERVALS OF MODEL RESULTS" if std_key is None else \
            "CONFIDENCE INTERVALS OF STANDARDIZED MODEL RESULTS"
        lines = ["", title, ""]
        if std_key:
            lines += ["STDYX Standardization", ""]
        lines += self._ci_header()
        for g in range(1, self.ngroups + 1):
            if self.ngroups > 1:
                lines += [f"Group {self.groups[g - 1]}", ""]
            for head, rows, _ in self._sections(g, std=std_key is not None):
                body = []
                for r in rows:
                    if std_key is None:
                        fixed = not r["free"] and r["op"] != ":="
                        vals = self._ci7(r["est"], 0.0 if fixed else self._se(r), None if fixed else r["_i"])
                    else:
                        s_ = self._std_row(std_key, r, g)
                        if s_ is None:
                            continue
                        vals = self._ci7(s_.get("est.std"), self._se(s_, std_key), s_["_i"], std_key)
                    body.append(f"    {self._item(r, head):<{self.width}}" + "".join(_f(v) for v in vals))
                if body:
                    lines += [head] + body + [""]
        return lines

    # -- MODEL INDIRECT effects ------------------------------------------
    def effects(self, title, kind, heading=True, ci=False):
        """TOTAL, TOTAL INDIRECT, SPECIFIC INDIRECT, AND DIRECT EFFECTS (unstandardized or standardized)."""
        lines = ["", title, ""] if heading else [title, ""]
        if ci and kind:
            lines += ["STDYX Standardization", ""]
        lines += self._ci_header() if ci else self._table_header()
        w = self.width

        def value(name):
            row = self.defined.get(name)
            if row is None:
                return None
            if kind is None:
                est, se, idx = row["est"], self._se(row), row["_i"]
            else:
                s_ = self.std[kind][1].get(name)
                if s_ is None:
                    return None
                est, se, idx = s_.get("est.std"), self._se(s_, kind), s_["_i"]
            if ci:
                return "".join(_f(v) for v in self._ci7(est, se, idx, kind))
            return _est_cols(est, se, fixed=False)

        def add(label, name):
            v = value(name)
            if v is not None:
                lines.append(f"  {label:<{w + 2}}{v}")

        for b in self.job.effects:
            via = f" via {b['via']}" if b["via"] else ""
            lines += [f"Effects from {b['x']} to {b['y']}{via}", ""]
            if b["kind"] == "IND":
                add("Total", b["total"])
                add("Total indirect", b["total_ind"])
                lines.append("")
            elif b["kind"] == "VIA":
                add("Sum of indirect", b["total_ind"])
                lines.append("")
            for i, (path, name) in enumerate(b["specific"], 1):
                lines.append(f"  Specific indirect {i}" if len(b["specific"]) > 1 else "  Specific indirect")
                for v in reversed(path[1:]):
                    lines.append(f"    {v}")
                v = value(name)
                lines.append(f"    {path[0]:<{w}}{v if v is not None else ''}")
                lines.append("")
            if b["direct"]:
                lines += ["  Direct", f"    {b['y']}"]
                v = value(b["direct"])
                lines += [f"    {b['x']:<{w}}{v if v is not None else ''}", ""]
            lines.append("")
        return lines

    def modindices(self):
        mi = self.r.get("modindices") or []
        thr = self.job.output.get("MODINDICES", "").split()
        thr = float(thr[0]) if thr else 10.0
        lines = ["", "MODEL MODIFICATION INDICES", "",
                 f"Minimum M.I. value for printing the modification index{thr:>13.3f}", "",
                 f"{'':<35}{'M.I.':>8}{'E.P.C.':>11}{'Std E.P.C.':>12}{'StdYX E.P.C.':>14}", ""]
        if not mi:
            lines += ["No modification indices above the minimum value.", ""]
            return lines
        groups = {}
        for row in mi:
            groups.setdefault(int(row.get("group") or 1), []).append(row)
        for g in sorted(groups):
            if self.ngroups > 1:
                lines += [f"Group {self.groups[g - 1]}", ""]
            for op, title, word in (("=~", "BY Statements", "BY"), ("~", "ON Statements", "ON"),
                                    ("~~", "WITH Statements", "WITH"), ("~1", "Means/Intercepts/Thresholds", "")):
                rows = [r for r in groups[g] if r["op"] == op]
                if not rows:
                    continue
                lines += [title, ""]
                for r in rows:
                    if op == "~~":
                        left, right = r["rhs"], r["lhs"]
                    elif op == "~1":
                        left, right = f"[ {r['lhs']} ]", ""
                    else:
                        left, right = r["lhs"], r["rhs"]
                    label = f"{left:<8} {word} {right}".rstrip() if word else left
                    lines.append(f"{label:<35}{_f(r.get('mi'), 3, 8)}{_f(r.get('epc'))}"
                                 f"{_f(r.get('sepc.lv'), 3, 12)}{_f(r.get('sepc.all'), 3, 14)}")
                lines.append("")
        return lines

    def footer(self):
        el = self.r.get("elapsed")
        lines = ["", ""]
        if el is not None:
            lines.append(f"     Elapsed Time:  {el:.1f} seconds")
        lines += ["", "", f"{APP_NAME} {__version__} by {AUTHOR} is free software (GNU GPL v3).",
                  "Estimation by lavaan (Rosseel, 2012, Journal of Statistical Software, 48(2), 1-36).",
                  "How to cite: Help > How to cite Latentio."]
        return lines


def format_output(job: Job, result: dict, input_name: str = "") -> str:
    if job.efa:
        from .output_efa import format_efa
        return format_efa(job, result, input_name)
    return MplusFormatter(job, result, input_name).render()


def format_error(input_text: str, error: Exception) -> str:
    job = Job(input_text=input_text)
    lines = MplusFormatter(job, {}, "").header()
    lines += ["INPUT INSTRUCTIONS", ""] + ["  " + l for l in input_text.strip("\n").splitlines()]
    msg = str(error)
    if not msg.startswith("*** ERROR"):
        kind = type(error).__name__
        where = " in DATA command" if kind == "DataError" else ""
        msg = f"*** ERROR{where}\n  " + msg.replace("\n", "\n  ")
    lines += ["", "", msg, "", "THE ANALYSIS WAS NOT RUN.", ""]
    return "\n".join(lines) + "\n"
