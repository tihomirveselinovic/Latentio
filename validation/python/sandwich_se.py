"""Robust (sandwich) standard errors for ML estimates, computed independently.

    V = A^-1 B A^-1
    A = observed information (minus the Hessian of the log-likelihood)
    B = sum over cases of g_i g_i'  (g_i = gradient of case i's log-likelihood)

This is the Huber-White sandwich estimator used by Mplus for ESTIMATOR = MLR.
"""
from __future__ import annotations

import numpy as np

from ml_estimates import observed_information, scores


def meat(model, theta, data):
    g = scores(model, theta, data)
    return g.T @ g


def sandwich(model, theta, data):
    A = observed_information(model, theta, data)
    B = meat(model, theta, data)
    Ai = np.linalg.inv(A)
    return Ai @ B @ Ai, A, B


def robust_se(model, theta, data):
    V, A, B = sandwich(model, theta, data)
    return np.sqrt(np.diag(V)), A, B


def ml_se(model, theta, data):
    """Ordinary ML standard errors (observed information), for comparison."""
    A = observed_information(model, theta, data)
    return np.sqrt(np.diag(np.linalg.inv(A)))
