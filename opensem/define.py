"""DEFINE command: new variables computed from the data (e.g. interactions).

Supported statements:
    INT = X*W;                     arithmetic with + - * / ** and parentheses
    SCORE = MEAN(Y1-Y5);           row mean / SUM(...) (missing if any item is missing)
    LX = LOG(X);                   LOG (natural), LOG10, EXP, SQRT, ABS
    CENTER X W (GRANDMEAN);        subtract the sample mean
    STANDARDIZE X W;               z-scores

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import ast
import re

import numpy as np
import pandas as pd

from .mplus_parser import MplusSyntaxError, expand_list, split_statements, tokenize_list

FUNCS = {
    "LOG": np.log, "LOG10": np.log10, "EXP": np.exp, "SQRT": np.sqrt, "ABS": np.abs,
}
ROW_FUNCS = {"MEAN", "SUM"}
NAME_RE = r"[A-Z_][A-Z0-9_]*"


def parse_define(body: str, names: list[str]) -> list[tuple]:
    """Return a list of operations: ("assign", target, expr_ast, text) / ("center", vars) / ("std", vars)."""
    ops = []
    for st in split_statements(body):
        s = " ".join(st.split()).upper()
        if s.startswith("IF ") or s.startswith("IF("):
            raise MplusSyntaxError("DEFINE", "IF ... THEN statements are not supported yet.")
        m = re.match(r"^CENTER\s+(.+?)\s*\(\s*(GRANDMEAN|GROUPMEAN[^)]*)\s*\)$", s)
        if m:
            if not m.group(2).startswith("GRANDMEAN"):
                raise MplusSyntaxError("DEFINE", "Only CENTER ... (GRANDMEAN) is supported.")
            ops.append(("center", expand_list(tokenize_list(m.group(1)), names)))
            continue
        if s.startswith("CENTER"):
            raise MplusSyntaxError("DEFINE", "Write CENTER variables (GRANDMEAN);")
        m = re.match(r"^STANDARDIZE\s+(.+)$", s)
        if m:
            ops.append(("std", expand_list(tokenize_list(m.group(1)), names)))
            continue
        m = re.match(rf"^({NAME_RE})\s*=\s*(.+)$", s)
        if not m:
            raise MplusSyntaxError("DEFINE", f"Cannot read: {st.strip()}")
        target, expr = m.group(1), m.group(2)

        def _expand_row(mm):
            vars_ = expand_list(tokenize_list(mm.group(2).replace(",", " ")), names)
            return f"{mm.group(1)}({', '.join(vars_)})"
        expr = re.sub(r"\b(MEAN|SUM)\s*\(([^)]*)\)", _expand_row, expr)
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError:
            raise MplusSyntaxError("DEFINE", f"Cannot read the expression: {st.strip()}")
        _check(tree.body, st)
        ops.append(("assign", target, tree.body, st.strip()))
        names = names + [target]
    return ops


def _check(node, st):
    ok = (ast.BinOp, ast.UnaryOp, ast.Name, ast.Constant, ast.Call, ast.Load,
          ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd)
    for n in ast.walk(node):
        if not isinstance(n, ok):
            raise MplusSyntaxError("DEFINE", f"Not allowed in DEFINE: {st.strip()}")
        if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float)):
            raise MplusSyntaxError("DEFINE", f"Only numbers are allowed as constants: {st.strip()}")
        if isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name) or (n.func.id not in FUNCS and n.func.id not in ROW_FUNCS):
                raise MplusSyntaxError("DEFINE", f"Unknown function in: {st.strip()} "
                                       f"(allowed: {', '.join(sorted(FUNCS) + sorted(ROW_FUNCS))})")


def _eval(node, df: pd.DataFrame):
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in df.columns:
            raise MplusSyntaxError("DEFINE", f"Unknown variable in DEFINE: {node.id}")
        col = df[node.id]
        if not pd.api.types.is_numeric_dtype(col):
            raise MplusSyntaxError("DEFINE", f"Variable {node.id} is not numeric.")
        return col.astype(float)
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, df)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        a, b = _eval(node.left, df), _eval(node.right, df)
        op = node.op
        with np.errstate(divide="ignore", invalid="ignore"):
            if isinstance(op, ast.Add):
                return a + b
            if isinstance(op, ast.Sub):
                return a - b
            if isinstance(op, ast.Mult):
                return a * b
            if isinstance(op, ast.Div):
                r = a / b
                return r.replace([np.inf, -np.inf], np.nan) if isinstance(r, pd.Series) else r
            if isinstance(op, ast.Pow):
                return a ** b
    if isinstance(node, ast.Call):
        fn = node.func.id
        if fn in ROW_FUNCS:
            cols = [_eval(a, df) for a in node.args]
            mat = pd.concat(cols, axis=1)
            return mat.mean(axis=1, skipna=False) if fn == "MEAN" else mat.sum(axis=1, skipna=False)
        if len(node.args) != 1:
            raise MplusSyntaxError("DEFINE", f"{fn} takes one argument.")
        with np.errstate(divide="ignore", invalid="ignore"):
            r = FUNCS[fn](_eval(node.args[0], df))
        return r.replace([np.inf, -np.inf], np.nan) if isinstance(r, pd.Series) else r
    raise MplusSyntaxError("DEFINE", "Cannot evaluate the expression.")


def apply_define(df: pd.DataFrame, ops: list[tuple]) -> pd.DataFrame:
    df = df.copy()
    for op in ops:
        if op[0] == "assign":
            val = _eval(op[2], df)
            if not isinstance(val, pd.Series):
                val = pd.Series(val, index=df.index)
            df[op[1]] = val
        else:
            for v in op[1]:
                if v not in df.columns:
                    raise MplusSyntaxError("DEFINE", f"Unknown variable in DEFINE: {v}")
                col = df[v].astype(float)
                if op[0] == "center":
                    df[v] = col - col.mean()
                else:
                    df[v] = (col - col.mean()) / col.std(ddof=1)
    return df
