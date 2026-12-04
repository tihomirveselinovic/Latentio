"""Output of an exploratory factor analysis (TYPE = EFA) in the layout of an Mplus .out file.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from .mplus_parser import Job, geomin_epsilon
from .output_mplus import SCALED, MplusFormatter, _aslist, _kv, _num, _pnorm2, _var_block


def _cell(v, star=False, w=14):
    v = _num(v)
    if v is None:
        return f"{'999.000':>{w}}" if not star else f"{'999.000':>{w - 1}} "
    s = f"{v:.3f}" + ("*" if star else " ")
    return f"{s:>{w}}"


def _plain(v, w=14):
    v = _num(v)
    return f"{'999.000' if v is None else f'{v:.3f}':>{w}}"


class EfaFormatter(MplusFormatter):
    def __init__(self, job: Job, result: dict, input_name: str = ""):
        super().__init__(job, result, input_name)
        self.efa = result.get("efa") or {}
        self.items = _aslist(self.efa.get("items"))
        self.sols = [s for s in _aslist(self.efa.get("solutions"))]
        self.rot = job.rotation + (" (ORTHOGONAL)" if job.rotation_orthogonal and job.rotation != "VARIMAX" else "")

    # ------------------------------------------------------------------ main
    def render(self) -> str:
        out: list[str] = []
        out += self.header()
        out += self.input_section()
        if self.r.get("error") and not self.sols:
            out += self.error_section()
            out += self.footer()
            return "\n".join(out) + "\n"
        out += self.efa_summary()
        out += self.efa_warnings()
        out += self.eigen_section()
        out += self.fit_summary()
        for s in self.sols:
            out += self.solution(s)
        out += self.footer()
        return "\n".join(out) + "\n"

    # ------------------------------------------------------------------ parts
    def efa_summary(self):
        job = self.job
        cont = [v for v in self.items if v not in job.categorical]
        cat = [v for v in self.items if v in job.categorical]
        lo, hi = job.efa
        lines = ["SUMMARY OF ANALYSIS", "",
                 _kv("Number of groups", 1),
                 _kv("Number of observations", self.efa.get("n", self.r.get("ntotal", "?"))), "",
                 _kv("Number of dependent variables", len(self.items)),
                 _kv("Number of independent variables", 0),
                 _kv("Number of continuous latent variables", 0), "",
                 "Observed dependent variables", ""]
        if cont:
            lines += ["  Continuous"] + _var_block(cont)
        if cat:
            lines += ["", "  Binary and ordered categorical (ordinal)"] + _var_block(cat)
        lines += ["", _kv("Estimator", job.resolved_estimator())]
        miss = self.r.get("missing") or ""
        if job.resolved_estimator() in ("ML", "MLR", "MLM", "MLMV") and not job.categorical:
            lines.append(_kv("Missing data handling", "FIML" if job.resolved_estimator() in ("ML", "MLR") else "LISTWISE"))
        elif miss:
            lines.append(_kv("Missing data handling", miss.upper()))
        lines += [_kv("Rotation", job.rotation),
                  _kv("Row standardization", "CORRELATION"),
                  _kv("Type of rotation", "ORTHOGONAL" if job.rotation_orthogonal else "OBLIQUE")]
        if job.rotation == "GEOMIN":
            eps = {geomin_epsilon(job, k) for k in range(max(lo, 2), hi + 1)}
            lines.append(_kv("Epsilon value", f"{eps.pop():g}" if len(eps) == 1 else "Varies"))
        if job.rotation == "OBLIMIN" and job.rotation_value is not None:
            lines.append(_kv("Gamma value", f"{job.rotation_value:g}"))
        lines += ["", "Input data file(s)", f"  {job.data_file}", ""]
        sh = self.r.get("split_half")
        if sh:
            lines += [f"*** NOTE: SPLITHALF = {sh['half']} ({sh['seed']}): this analysis uses random half {sh['half']} "
                      f"of the data file", f"  ({self.r.get('data_rows', '?')} of the cases). The other half "
                      f"(SPLITHALF = {3 - sh['half']}) can be used for a CFA.", ""]
        return lines + [""]

    def efa_warnings(self):
        lines = []
        for w in _aslist(self.r.get("warnings")):
            lines += ["*** WARNING", "  " + " ".join(str(w).replace("lavaan->", "").split()), ""]
        if not self.r.get("split_half"):
            lines += ["*** NOTE: If a CFA will be run to confirm the factors found here, results are more",
                      "  convincing when the CFA uses other data than the EFA. ANALYSIS: SPLITHALF = 1; runs",
                      "  the EFA on a random half of the cases; the CFA can then use SPLITHALF = 2;.", ""]
        return lines

    def _row_vector(self, title, values, labels=None):
        labels = labels or [str(i + 1) for i in range(len(values))]
        lines = [f"           {title}"]
        for start in range(0, len(values), 5):
            cols = labels[start:start + 5]
            lines.append("           " + "".join(f"{c:>14}" for c in cols))
            lines.append("           " + "".join(f"{'________':>14}" for _ in cols))
            lines.append(f" {'':<10}" + "".join(_plain(v) for v in values[start:start + 5]))
            lines.append("")
        return lines

    def eigen_section(self):
        lines = ["", "RESULTS FOR EXPLORATORY FACTOR ANALYSIS", ""]
        eig = _aslist(self.efa.get("eigen"))
        if eig:
            lines += self._row_vector("EIGENVALUES FOR SAMPLE CORRELATION MATRIX", eig)
            if self.job.categorical:
                lines += ["           (polychoric/tetrachoric correlations of the CATEGORICAL variables)", ""]
        pa = self.efa.get("parallel")
        if pa and eig:
            mean, p95 = _aslist(pa.get("mean")), _aslist(pa.get("p95"))
            lines += ["", "PARALLEL ANALYSIS (Latentio addition; Horn, 1965)", "",
                      f"  Eigenvalues of the sample correlation matrix compared with eigenvalues of",
                      f"  {pa.get('iterations')} random data sets of the same size (normal data, seed 12345).", "",
                      "                     Sample     Random data    Random data",
                      "      Factor     eigenvalue           mean  95th percentile",
                      "      ______     __________    ___________  _______________"]
            for i, v in enumerate(eig):
                mark = "  <- above random" if _num(v) is not None and _num(v) > _num(p95[i]) else ""
                lines.append(f"      {i + 1:>6}{_plain(v, 15)}{_plain(mean[i], 15)}{_plain(p95[i], 17)}{mark}")
            sug = pa.get("suggested")
            lines += ["", f"  Number of factors suggested by parallel analysis (95th percentile):{sug:>4}",
                      "  Use it together with the fit of the solutions and their interpretability.", ""]
        kmo, bt = self.efa.get("kmo"), self.efa.get("bartlett")
        if kmo or bt:
            lines += ["", "SAMPLING ADEQUACY (Latentio addition)", ""]
            if kmo:
                k = _num(kmo.get("overall"))
                label = ("marvelous" if k >= .9 else "meritorious" if k >= .8 else "middling" if k >= .7 else
                         "mediocre" if k >= .6 else "miserable" if k >= .5 else "unacceptable") if k is not None else ""
                lines.append(f"  Kaiser-Meyer-Olkin measure (KMO){k:>14.3f}   ({label}; Kaiser, 1974)")
            if bt:
                p = _num(bt.get("p"))
                ptxt = "< .001" if p is not None and p < .001 else (f"{p:.3f}" if p is not None else "n/a")
                lines.append(f"  Bartlett's test of sphericity     Chi-square = {_num(bt.get('chisq')):.3f}, "
                             f"df = {int(_num(bt.get('df')) or 0)}, p {ptxt if ptxt.startswith('<') else '= ' + ptxt}")
            if kmo and kmo.get("items") is not None:
                lines += ["", "  KMO for each variable (values below .50 indicate a problem)"]
                vals = _aslist(kmo.get("items"))
                for start in range(0, len(self.items), 5):
                    cols = self.items[start:start + 5]
                    lines.append("           " + "".join(f"{c:>14}" for c in cols))
                    lines.append(f" {'':<10}" + "".join(_plain(v) for v in vals[start:start + 5]))
            lines.append("")
        return lines + [""]

    def _chi(self, s):
        f = s.get("fit") or {}
        scaled = self.job.resolved_estimator() in SCALED and f.get("chisq.scaled") is not None
        sfx = ".scaled" if scaled else ""
        return f.get("npar"), f.get("chisq" + sfx), f.get("df" + sfx) if scaled else f.get("df"), f.get("pvalue" + sfx)

    def fit_summary(self):
        lines = ["", "SUMMARY OF MODEL FIT INFORMATION", "",
                 "                 Number of                   Degrees of",
                 "     Model      Parameters      Chi-Square    Freedom     P-Value", ""]
        for s in self.sols:
            k = s.get("nfactors")
            if not s.get("fit"):
                lines.append(f"     {k}-factor     (not estimated)")
                continue
            npar, chi, df, p = self._chi(s)
            lines.append(f"     {str(k) + '-factor':<10}{int(_num(npar) or 0):>11}{_num(chi) or 0:>16.3f}"
                         f"{int(_num(df) or 0):>11}{_num(p) or 0:>12.4f}")
        if self.job.resolved_estimator() == "ML" and len(self.sols) > 1:
            lines += ["", "                                               Degrees of",
                      "     Models Compared              Chi-Square    Freedom     P-Value", ""]
            for a, b in zip(self.sols, self.sols[1:]):
                if not (a.get("fit") and b.get("fit")):
                    continue
                _, ca, da, _ = self._chi(a)
                _, cb, db, _ = self._chi(b)
                diff, ddf = (_num(ca) or 0) - (_num(cb) or 0), int((_num(da) or 0) - (_num(db) or 0))
                p = _chisq_p(diff, ddf)
                lines.append(f"     {a['nfactors']}-factor against {b['nfactors']}-factor"
                             f"{diff:>20.3f}{ddf:>11}{p:>12.4f}")
        if self.job.resolved_estimator() != "ML" and len(self.sols) > 1:
            lines += ["", "  * Chi-square difference tests between the solutions are shown only for ESTIMATOR = ML."]
        return lines + ["", ""]

    def _matrix(self, title, mat, stars=None, lower=False, names=None):
        names = names or self.items
        ncol = len(mat[0]) if mat else 0
        lines = [f"           {title}"]
        for start in range(0, ncol, 5):
            cols = list(range(start, min(ncol, start + 5)))
            lines.append("           " + "".join(f"{c + 1:>14}" for c in cols))
            lines.append("           " + "".join(f"{'________':>14}" for _ in cols))
            for i, rn in enumerate(names):
                if lower and i < start:
                    continue
                cells = []
                for j in cols:
                    if lower and j > i:
                        break
                    v = mat[i][j]
                    if stars is not None:
                        cells.append(_cell(v, bool(stars[i][j])))
                    else:
                        cells.append(_plain(v))
                lines.append(f" {rn:<10}" + "".join(cells))
            lines.append("")
        return lines

    def solution(self, s):
        k = s.get("nfactors")
        lines = ["", f"EXPLORATORY FACTOR ANALYSIS WITH {k} FACTOR(S):", ""]
        for w in _aslist(s.get("warnings")):
            lines += ["*** WARNING", "  " + " ".join(str(w).replace("lavaan->", "").split()), ""]
        if s.get("error"):
            lines += ["*** ERROR", "  " + str(s["error"]), "",
                      "THE MODEL ESTIMATION DID NOT TERMINATE NORMALLY.", ""]
            return lines
        if not s.get("converged"):
            lines += ["THE MODEL ESTIMATION DID NOT TERMINATE NORMALLY DUE TO NON-CONVERGENCE.", ""]
            return lines
        if s.get("heywood"):
            lines += ["*** WARNING", "  A residual variance is negative (Heywood case). This solution should not be",
                      "  interpreted; consider fewer factors.", ""]
        lines += ["THE MODEL ESTIMATION TERMINATED NORMALLY", ""]
        saved = self.r
        self.r = dict(saved, fit=s.get("fit"))
        try:
            lines += self.fit_section()
        finally:
            self.r = saved
        L, Lse = s.get("loadings") or [], s.get("loadings_se") or []
        phi, phise = s.get("phi") or [], s.get("phi_se") or []
        rv, rvse = _aslist(s.get("resvar")), _aslist(s.get("resvar_se"))
        L = [_aslist(r) for r in L]
        Lse = [_aslist(r) for r in Lse]
        phi = [_aslist(r) for r in phi] if k > 1 else [[1.0]]
        phise = [_aslist(r) for r in phise] if k > 1 else [[0.0]]
        no_se = bool(s.get("no_se"))
        rotname = self.job.rotation if k > 1 else ""
        stars = None
        if not no_se:
            stars = [[_sig(L[i][j], Lse[i][j]) for j in range(k)] for i in range(len(L))]
        title = f"{rotname} ROTATED LOADINGS".strip() if k > 1 else "FACTOR LOADINGS"
        lines += self._matrix(title + ("" if no_se else " (* significant at 5% level)"), L, stars)
        if k > 1:
            pst = None if no_se else [[_sig(phi[i][j], phise[i][j]) if i != j else False for j in range(k)]
                                      for i in range(k)]
            lines += self._matrix(f"{rotname} FACTOR CORRELATIONS" + ("" if no_se else " (* significant at 5% level)"),
                                  phi, pst, lower=True, names=[str(i + 1) for i in range(k)])
        lines += self._row_vector("ESTIMATED RESIDUAL VARIANCES", rv, self.items)
        if no_se:
            lines += [f"  Standard errors are not available for {self.job.rotation} rotation.", ""]
        else:
            lines += self._matrix(f"S.E. {title}", Lse)
            if k > 1:
                lines += self._matrix(f"S.E. {rotname} FACTOR CORRELATIONS", phise, lower=True,
                                      names=[str(i + 1) for i in range(k)])
            lines += self._row_vector("S.E. ESTIMATED RESIDUAL VARIANCES", rvse, self.items)
            z = [[_z(L[i][j], Lse[i][j]) for j in range(k)] for i in range(len(L))]
            lines += self._matrix(f"Est./S.E. {title}", z)
        lines += [""]
        return lines


def _z(est, se):
    est, se = _num(est), _num(se)
    if est is None or se is None or se <= 0:
        return None
    return est / se


def _sig(est, se):
    z = _z(est, se)
    return z is not None and _pnorm2(z) < 0.05


def _chisq_p(x, df):
    """Upper tail probability of a chi-square distribution (regularized gamma)."""
    import math
    if df <= 0:
        return float("nan")
    if x <= 0:
        return 1.0
    a, xx = df / 2.0, x / 2.0
    # series for the lower regularized gamma P(a, x), continued fraction for Q when x is large
    if xx < a + 1:
        term = total = 1.0 / a
        n = a
        for _ in range(500):
            n += 1
            term *= xx / n
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(-xx + a * math.log(xx) - math.lgamma(a)))
    b = xx + 1 - a
    c, d = 1e300, 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return math.exp(-xx + a * math.log(xx) - math.lgamma(a)) * h


def format_efa(job: Job, result: dict, input_name: str = "") -> str:
    return EfaFormatter(job, result, input_name).render()
