"""Reading data files: Excel, SPSS, CSV/TXT and Mplus-style .dat files.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import re

import numpy as np
import pandas as pd

SUPPORTED = (".xlsx", ".xlsm", ".xls", ".sav", ".csv", ".txt", ".dat", ".tsv")
FILE_FILTER = "Data files (*.xlsx *.xls *.sav *.csv *.txt *.dat *.tsv);;All files (*)"


class DataError(Exception):
    pass


def clean_name(name: str) -> str:
    """Upper-case variable name that is valid in lavaan syntax."""
    n = re.sub(r"[^\w.]", "_", str(name).strip()).upper()
    if not n or n[0].isdigit() or n[0] == ".":
        n = "V_" + n
    return n


def _looks_numeric(tok: str) -> bool:
    tok = tok.strip().strip('"')
    if tok in ("", ".", "*", "NA"):
        return True
    try:
        float(tok)
        return True
    except ValueError:
        return False


def _read_text(path: str, names: list[str] | None) -> pd.DataFrame:
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        first = ""
        for line in fh:
            if line.strip():
                first = line
                break
    if not first:
        raise DataError(f"The data file is empty: {path}")
    if "\t" in first:
        sep = "\t"
    elif "," in first:
        sep = ","
    elif ";" in first:
        sep = ";"
    else:
        sep = r"\s+"
    tokens = [t for t in re.split(sep if sep != r"\s+" else r"\s+", first.strip()) if t != ""]
    has_header = not all(_looks_numeric(t) for t in tokens)
    df = pd.read_csv(path, sep=sep, header=0 if has_header else None, engine="python",
                     dtype=str, keep_default_na=False, skipinitialspace=True)
    if not has_header:
        if not names:
            raise DataError("The data file has no variable names in the first row. "
                            "List them with VARIABLE: NAMES = ...;")
        if len(names) != df.shape[1]:
            raise DataError(f"NAMES lists {len(names)} variables, but the data file has {df.shape[1]} columns.")
        df.columns = names
    # convert columns that are numeric; keep text columns as text
    for c in df.columns:
        col = df[c].str.strip()
        num = pd.to_numeric(col.replace({".": np.nan, "*": np.nan, "": np.nan, "NA": np.nan}), errors="coerce")
        bad = num.isna() & ~col.isin([".", "*", "", "NA"])
        df[c] = col if bad.any() else num
    return df


def read_data(path: str, names: list[str] | None = None, value_labels: dict | None = None) -> pd.DataFrame:
    """Read a data file; returns a DataFrame with upper-case column names."""
    if not os.path.isfile(path):
        raise DataError(f"Data file not found: {path}\n"
                        "  Choose your data with File > Open data... (or the 'Open data...' button);\n"
                        "  OpenSEM-Studio then writes the correct DATA: FILE line into the input for you.")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm", ".xls"):
        df = pd.read_excel(path, sheet_name=0)
    elif ext == ".sav":
        import pyreadstat
        df, meta = pyreadstat.read_sav(path, apply_value_formats=False)
        if value_labels is not None:
            value_labels.update({clean_name(k): v for k, v in meta.variable_value_labels.items()})
    else:
        df = _read_text(path, [n.upper() for n in names] if names else None)
        names = None  # already applied
    df = df.dropna(axis=1, how="all") if ext in (".xlsx", ".xlsm", ".xls") else df
    if names:
        if len(names) == df.shape[1]:
            df.columns = names
        else:
            raise DataError(f"NAMES lists {len(names)} variables, but the data file has {df.shape[1]} columns.")
    df.columns = [clean_name(c) for c in df.columns]
    dups = df.columns[df.columns.duplicated()].tolist()
    if dups:
        raise DataError(f"Duplicate variable names in the data: {', '.join(dups)}")
    return df


def apply_missing(df: pd.DataFrame, missing: dict) -> pd.DataFrame:
    df = df.copy()
    if not missing:
        return df
    if "ALL" in missing:
        for c in df.columns:
            if pd.api.types.is_numeric_dtype(df[c]):
                df[c] = df[c].where(~df[c].isin(missing["ALL"]))
    for var, vals in missing.items():
        if var in ("ALL", "FLAG"):
            continue
        if var not in df.columns:
            raise DataError(f"MISSING refers to an unknown variable: {var}")
        df[var] = df[var].where(~df[var].isin(vals))
    return df


def describe(df: pd.DataFrame) -> list[dict]:
    """Short description per variable for the variable list in the GUI."""
    out = []
    for c in df.columns:
        s = df[c]
        numeric = pd.api.types.is_numeric_dtype(s)
        out.append({
            "name": c,
            "type": "numeric" if numeric else "text",
            "n": int(s.notna().sum()),
            "missing": int(s.isna().sum()),
            "levels": int(s.nunique(dropna=True)),
        })
    return out
