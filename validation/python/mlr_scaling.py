"""MLR chi-square scaling, computed independently (formulas documented by Mplus).

For a model with p parameters, log-likelihood L, observed information A and
"meat" B (sum of case-wise score cross-products), the log-likelihood scaling
correction factor is

    c = tr(A^-1 B) / p.

For the model (H0) and the unrestricted model (H1: free means and covariances):

    cd = (p1 * c1 - p0 * c0) / (p1 - p0)        chi-square scaling correction factor
    T  = 2 (L1 - L0) / cd                       MLR (scaled) chi-square, df = p1 - p0

The baseline (independence) model has free means and variances and zero
covariances; its scaled chi-square is computed the same way. Fit indices from
the scaled statistics (as Mplus reports them for MLR):

    CFI   = 1 - max(T - df, 0) / max(T - df, Tb - dfb, 0)
    TLI   = (Tb/dfb - T/df) / (Tb/dfb - 1)
    RMSEA = sqrt(max((T - df) / (df * N), 0))
"""
from __future__ import annotations

import numpy as np

from ml_estimates import Model, Param, fit_ml, loglik
from sandwich_se import sandwich


def scaling_factor(model, theta, data):
    _, A, B = sandwich(model, theta, data)
    return float(np.trace(np.linalg.solve(A, B)) / len(theta))


def saturated_model(observed):
    m = Model(list(observed), [])
    for i, a in enumerate(observed):
        for b in observed[i:]:
            m.params.append(Param("S", a, b))
    return m


def baseline_model(observed):
    m = Model(list(observed), [])
    for a in observed:
        m.params.append(Param("S", a, a))
    return m


def saturated_estimates(model, data):
    """Closed-form ML estimates of the unrestricted model: means and covariances (divisor N)."""
    mu = data.mean(axis=0)
    S = np.cov(data, rowvar=False, bias=True)
    theta = list(mu)
    for p in model.free():
        i, j = model.observed.index(p.row), model.observed.index(p.col)
        theta.append(S[i, j])
    return np.array(theta)


def baseline_estimates(model, data):
    mu = data.mean(axis=0)
    v = data.var(axis=0)
    return np.array(list(mu) + list(v))


def mlr_fit(model, theta0, data):
    """Everything Mplus reports for MLR fit, from scratch."""
    n, p = data.shape
    L0 = loglik(model, theta0, data)
    p0 = len(theta0)
    c0 = scaling_factor(model, theta0, data)

    sat = saturated_model(model.observed)
    t1 = saturated_estimates(sat, data)
    L1 = loglik(sat, t1, data)
    p1 = len(t1)
    c1 = scaling_factor(sat, t1, data)

    base = baseline_model(model.observed)
    tb = baseline_estimates(base, data)
    Lb = loglik(base, tb, data)
    pb = len(tb)
    cb = scaling_factor(base, tb, data)

    df = p1 - p0
    cd = (p1 * c1 - p0 * c0) / df
    T_ml = 2 * (L1 - L0)
    T = T_ml / cd

    dfb = p1 - pb
    cdb = (p1 * c1 - pb * cb) / dfb
    Tb = 2 * (L1 - Lb) / cdb

    cfi = 1 - max(T - df, 0) / max(T - df, Tb - dfb, 0)
    tli = (Tb / dfb - T / df) / (Tb / dfb - 1)
    rmsea = np.sqrt(max((T - df) / (df * n), 0))
    return {
        "npar": p0, "logl": L0, "unrestricted.logl": L1,
        "scaling.factor.h0": c0, "scaling.factor.h1": c1,
        "chisq": T_ml, "chisq.scaled": T, "df": df, "chisq.scaling.factor": cd,
        "baseline.chisq.scaled": Tb, "baseline.df": dfb,
        "cfi.scaled": cfi, "tli.scaled": tli, "rmsea.scaled": rmsea,
    }


__all__ = ["mlr_fit", "scaling_factor", "fit_ml"]
