"""Independent maximum likelihood estimation for linear structural equation models.

Does NOT use lavaan, R or any part of Latentio. Only numpy and scipy.

A model is written in RAM form (McArdle & McDonald, 1984):
    A  directed paths  (loadings: indicator <- factor; regressions: y <- x)
    S  symmetric paths (variances, residual variances, covariances)
    F  selects the observed variables
    Sigma(theta) = F (I - A)^-1 S (I - A)^-T F'
    mu(theta)    = nu   (one free intercept per observed variable; factor means 0)

Parameters theta = [nu (p intercepts), free entries of A and S].
This is the parameterization Mplus uses for a single-group model with
continuous indicators and ESTIMATOR = ML or MLR (intercepts are free parameters
and counted in the number of free parameters).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import optimize


@dataclass
class Param:
    kind: str            # "A" (directed) or "S" (symmetric)
    row: str             # A: target (e.g. indicator) / S: first variable
    col: str             # A: source (e.g. factor)    / S: second variable
    fixed: float | None = None   # value if fixed, None if free


@dataclass
class Model:
    observed: list[str]
    latent: list[str]
    params: list[Param] = field(default_factory=list)

    # ---- model building helpers (Mplus-like defaults written out explicitly)
    def by(self, factor, indicators):
        for i, ind in enumerate(indicators):
            self.params.append(Param("A", ind, factor, 1.0 if i == 0 else None))  # first loading fixed at 1

    def on(self, y, xs):
        for x in xs:
            self.params.append(Param("A", y, x))

    def var(self, v):
        self.params.append(Param("S", v, v))

    def cov(self, a, b):
        self.params.append(Param("S", a, b))

    # ---- structure
    @property
    def vars(self):
        return self.observed + self.latent

    def free(self):
        return [p for p in self.params if p.fixed is None]

    def labels(self):
        """Parameter names in the order of theta (intercepts first)."""
        out = [("~1", v, "") for v in self.observed]
        for p in self.free():
            if p.kind == "A":
                op = "=~" if p.col in self.latent and p.row in self.observed else "~"
                out.append((op, p.col, p.row) if op == "=~" else (op, p.row, p.col))
            else:
                out.append(("~~", p.row, p.col))
        return out

    def matrices(self, theta):
        n, p = len(self.vars), len(self.observed)
        idx = {v: i for i, v in enumerate(self.vars)}
        A = np.zeros((n, n))
        S = np.zeros((n, n))
        k = p
        for prm in self.params:
            val = prm.fixed if prm.fixed is not None else theta[k]
            if prm.fixed is None:
                k += 1
            i, j = idx[prm.row], idx[prm.col]
            if prm.kind == "A":
                A[i, j] = val
            else:
                S[i, j] = S[j, i] = val
        return A, S

    def implied(self, theta):
        """(mu, Sigma) implied by theta."""
        p = len(self.observed)
        A, S = self.matrices(theta)
        n = A.shape[0]
        B = np.linalg.inv(np.eye(n) - A)
        omega = B @ S @ B.T
        return np.asarray(theta[:p], float), omega[:p, :p]

    def dsigma(self, theta):
        """Exact derivatives dSigma/dtheta_k for the structural parameters (list of p x p matrices)."""
        p = len(self.observed)
        A, S = self.matrices(theta)
        n = A.shape[0]
        idx = {v: i for i, v in enumerate(self.vars)}
        B = np.linalg.inv(np.eye(n) - A)
        out = []
        for prm in self.free():
            i, j = idx[prm.row], idx[prm.col]
            E = np.zeros((n, n))
            if prm.kind == "A":
                E[i, j] = 1.0
                M = B @ E @ B @ S @ B.T
                d = M + M.T
            else:
                E[i, j] = 1.0
                E[j, i] = 1.0
                d = B @ E @ B.T
            out.append(d[:p, :p])
        return out

    def start(self, data):
        """Simple start values: means; loadings 1; variances half of the observed variance."""
        p = len(self.observed)
        s2 = data.var(axis=0)
        theta = list(data.mean(axis=0))
        for prm in self.free():
            if prm.kind == "A":
                theta.append(1.0 if prm.col in self.latent and prm.row in self.observed else 0.0)
            elif prm.row == prm.col:
                if prm.row in self.observed:
                    theta.append(0.5 * s2[self.observed.index(prm.row)])
                else:
                    theta.append(0.05 + 0.5 * float(np.min(s2)))
            else:
                theta.append(0.0)
        return np.array(theta)


def loglik_cases(model: Model, theta, data):
    """Log-likelihood of each case (multivariate normal)."""
    mu, sigma = model.implied(theta)
    p = data.shape[1]
    sign, logdet = np.linalg.slogdet(sigma)
    if sign <= 0:
        return np.full(data.shape[0], -np.inf)
    inv = np.linalg.inv(sigma)
    d = data - mu
    q = np.einsum("ij,jk,ik->i", d, inv, d)
    return -0.5 * (p * np.log(2 * np.pi) + logdet + q)


def loglik(model: Model, theta, data):
    return float(loglik_cases(model, theta, data).sum())


def scores(model: Model, theta, data):
    """Case-wise gradient of the log-likelihood, N x q (analytic)."""
    mu, sigma = model.implied(theta)
    inv = np.linalg.inv(sigma)
    d = data - mu
    g_mu = d @ inv                                           # N x p
    dS = model.dsigma(theta)
    # dl_i/dSigma = -1/2 (inv - inv d d' inv)
    w = d @ inv                                              # N x p
    g_s = np.empty((data.shape[0], len(dS)))
    for k, D in enumerate(dS):
        tr = np.sum(inv * D)                                 # tr(inv D)
        quad = np.einsum("ij,jk,ik->i", w, D, w)             # d' inv D inv d
        g_s[:, k] = -0.5 * (tr - quad)
    return np.hstack([g_mu, g_s])


def fit_ml(model: Model, data, tol=1e-12):
    """ML estimates: BFGS on the log-likelihood with analytic gradients, then Newton polishing."""
    theta = model.start(data)

    def f(t):
        v = -loglik(model, t, data)
        return v if np.isfinite(v) else 1e20

    def g(t):
        return -scores(model, t, data).sum(axis=0)

    res = optimize.minimize(f, theta, jac=g, method="BFGS", options={"gtol": 1e-9, "maxiter": 20000})
    theta = res.x
    # trust-region Newton with the observed information (robust when BFGS stops early)
    res = optimize.minimize(f, theta, jac=g, hess=lambda t: observed_information(model, t, data),
                            method="trust-exact", options={"gtol": 1e-10, "maxiter": 500})
    theta = res.x
    for _ in range(50):                      # final Newton polishing with step halving
        H = observed_information(model, theta, data)
        step = np.linalg.solve(H, g(theta))   # H = -Hessian, g = -gradient  ->  Newton step = -H^-1 g
        lam = 1.0
        while lam > 1e-6:
            new = theta - lam * step
            if np.isfinite(f(new)) and f(new) <= f(theta) + 1e-10:
                break
            lam /= 2
        else:
            break
        theta = new
        if np.max(np.abs(lam * step)) < tol:
            break
    return theta


def observed_information(model: Model, theta, data, h=1e-5):
    """Observed information -d2 logL / dtheta dtheta' (central differences of the analytic gradient)."""
    q = len(theta)
    H = np.empty((q, q))
    for k in range(q):
        e = np.zeros(q)
        e[k] = h * max(1.0, abs(theta[k]))
        gp = scores(model, theta + e, data).sum(axis=0)
        gm = scores(model, theta - e, data).sum(axis=0)
        H[:, k] = -(gp - gm) / (2 * e[k])
    return 0.5 * (H + H.T)
