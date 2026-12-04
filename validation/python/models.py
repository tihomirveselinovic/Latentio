"""The three validation models, written directly in Python (not through Latentio's parser).

Each model is the same as the Mplus/Latentio input of the same name in ../mplus/.
Mplus defaults are written out explicitly: first loading fixed at 1, residual
variances of indicators, variances of factors, covariances among exogenous
factors, residual variances of endogenous factors.
"""
from __future__ import annotations

import os

import numpy as np

from ml_estimates import Model

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")


def _load(name, names):
    data = np.loadtxt(os.path.join(DATA, name))
    assert data.shape[1] == len(names)
    return data


def test1():
    obs = [f"X{i}" for i in range(1, 10)]
    m = Model(obs, ["VISUAL", "TEXTUAL", "SPEED"])
    m.by("VISUAL", ["X1", "X2", "X3"])
    m.by("TEXTUAL", ["X4", "X5", "X6"])
    m.by("SPEED", ["X7", "X8", "X9"])
    for v in obs + m.latent:
        m.var(v)
    m.cov("VISUAL", "TEXTUAL")
    m.cov("VISUAL", "SPEED")
    m.cov("TEXTUAL", "SPEED")
    return m, _load("continuous_cfa.dat", obs)


def test2():
    obs = [f"X{i}" for i in range(1, 10)]
    m = Model(obs, ["VISUAL", "TEXTUAL", "SPEED"])
    m.by("VISUAL", ["X1", "X2", "X3", "X9"])
    m.by("TEXTUAL", ["X4", "X5", "X6"])
    m.by("SPEED", ["X7", "X8", "X9"])
    for v in obs + m.latent:
        m.var(v)
    m.cov("VISUAL", "TEXTUAL")
    m.cov("VISUAL", "SPEED")
    m.cov("TEXTUAL", "SPEED")
    m.cov("X2", "X3")
    return m, _load("correlated_factors.dat", obs)


def test3():
    obs = [f"Y{i}" for i in range(1, 9)] + ["X1", "X2", "X3"]
    m = Model(obs, ["IND60", "DEM60", "DEM65"])
    m.by("IND60", ["X1", "X2", "X3"])
    m.by("DEM60", ["Y1", "Y2", "Y3", "Y4"])
    m.by("DEM65", ["Y5", "Y6", "Y7", "Y8"])
    m.on("DEM60", ["IND60"])
    m.on("DEM65", ["IND60", "DEM60"])
    for v in obs + m.latent:
        m.var(v)   # for DEM60/DEM65 this is the residual variance
    for a, b in (("Y1", "Y5"), ("Y2", "Y4"), ("Y2", "Y6"), ("Y3", "Y7"), ("Y4", "Y8"), ("Y6", "Y8")):
        m.cov(a, b)
    return m, _load("sem_model.dat", obs)


MODELS = {"test1": test1, "test2": test2, "test3": test3}
