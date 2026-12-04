"""Runs an analysis: prepares data, calls the R/lavaan engine, returns results.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import json
import os
import threading
import shutil
import subprocess
import sys
import tempfile
import time

import pandas as pd

from .applog import get_logger
from .data_io import DataError, apply_missing, read_data
from .mplus_parser import (ROTATIONS, Job, MplusSyntaxError, geomin_epsilon, lavaan_missing_option,
                           parse_input)


class EngineError(Exception):
    pass


class Cancelled(Exception):
    pass


def default_cores() -> int:
    """All processor cores minus one (at least one)."""
    return max(1, (os.cpu_count() or 2) - 1)


def app_base_dir() -> str:
    """Folder of the installed program (or of the source tree)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "opensem", *parts)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), *parts)


def find_rscript(custom: str | None = None) -> str:
    candidates = []
    if custom:
        candidates.append(custom)
    if os.environ.get("OPENSEM_RSCRIPT"):
        candidates.append(os.environ["OPENSEM_RSCRIPT"])
    base = app_base_dir()
    candidates += [os.path.join(base, "R", "bin", "Rscript.exe"),
                   os.path.join(base, "R", "bin", "x64", "Rscript.exe"),
                   os.path.join(base, "R", "bin", "Rscript")]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    found = shutil.which("Rscript")
    if found:
        return found
    raise EngineError("R was not found. Latentio includes R in its installer; if you run Latentio "
                      "from source, install R and the lavaan package, or set the R path in Settings.")


def split_half_rows(n: int, half: int, seed: int) -> list[int]:
    """Rows (0-based, sorted) of the random half 1 or 2 of n cases; the same seed always gives the same split."""
    import numpy as np
    perm = np.random.default_rng(seed).permutation(n)
    cut = (n + 1) // 2
    rows = perm[:cut] if half == 1 else perm[cut:]
    return sorted(int(r) for r in rows)


def prepare_data(job: Job, input_dir: str) -> tuple[pd.DataFrame, list[str]]:
    path = job.data_file
    if not os.path.isabs(path):
        path = os.path.join(input_dir, path)
    df = read_data(path, job.names or None)
    if job.split_half:
        df = df.iloc[split_half_rows(len(df), job.split_half, job.split_seed)].reset_index(drop=True)
    df = apply_missing(df, job.missing)
    if job.define_ops:
        from .define import apply_define
        df = apply_define(df, job.define_ops)
    if job.usevariables:
        unknown = [v for v in job.usevariables if v not in df.columns]
        if unknown:
            raise MplusSyntaxError("VARIABLE", "USEVARIABLES lists variables that are not in the data: "
                                   + ", ".join(unknown))
    unknown = [v for v in job.model_vars if v not in df.columns]
    if unknown:
        raise MplusSyntaxError("MODEL", "Unknown variable(s) in MODEL: " + ", ".join(unknown)
                               + ". They are neither in the data nor defined as latent variables (BY).")
    if job.usevariables:
        not_used = [v for v in job.model_vars if v not in job.usevariables]
        if not_used:
            raise MplusSyntaxError("MODEL", "Variable(s) used in MODEL but not listed in USEVARIABLES: "
                                   + ", ".join(not_used))
    cols = list(job.model_vars)
    for c in cols:
        if not pd.api.types.is_numeric_dtype(df[c]):
            raise DataError(f"Variable {c} contains text values. Model variables must be numeric.")
    for c in job.categorical:
        if c not in cols:
            raise MplusSyntaxError("VARIABLE", f"CATEGORICAL variable {c} is not used in the MODEL.")
    if job.cluster:
        if job.cluster not in df.columns:
            raise MplusSyntaxError("VARIABLE", f"CLUSTER variable {job.cluster} is not in the data.")
        df = df[df[job.cluster].notna()]
        cols = cols + [job.cluster]
    if job.grouping:
        if job.grouping not in df.columns:
            raise MplusSyntaxError("VARIABLE", f"GROUPING variable {job.grouping} is not in the data.")
        g = df[job.grouping]
        if job.groups:
            codes = {float(k): v for k, v in job.groups.items()}
            g = pd.to_numeric(g, errors="coerce").map(codes)
        df = df.assign(**{job.grouping: g})
        df = df[df[job.grouping].notna()]
        cols = cols + [job.grouping]
    return df[cols].copy(), cols


def _kill_tree(proc):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        proc.kill()


def run_job(job: Job, input_dir: str, rscript: str | None = None, timeout: int = 6 * 3600,
            progress=None, cancel: threading.Event | None = None, cores: int | None = None) -> dict:
    """Run the analysis. progress(done, total) is called during bootstrap; set `cancel` to stop."""
    log = get_logger()
    rs = find_rscript(rscript)
    log.info("run_job: Rscript=%s input_dir=%s data=%s", rs, input_dir, job.data_file)
    df, _ = prepare_data(job, input_dir)
    log.info("data prepared: %d rows, %d columns", len(df), df.shape[1])
    tmp = tempfile.mkdtemp(prefix="opensem_")
    try:
        data_csv = os.path.join(tmp, "data.csv")
        df.to_csv(data_csv, index=False, na_rep="NA")
        progress_file = os.path.join(tmp, "progress.txt")
        spec = {
            "data": data_csv,
            "model": job.lavaan_model,
            "estimator": job.resolved_estimator(),
            "missing": lavaan_missing_option(job),
            "ordered": job.categorical,
            "group": job.grouping or "",
            "cluster": job.cluster or "",
            "sampstat": "SAMPSTAT" in job.output,
            "bootstrap": job.bootstrap,
            "standardized": "STANDARDIZED" in job.output,
            "bseed": job.bseed,
            "cores": cores or default_cores(),
            "progress": progress_file,
        }
        if job.efa:
            lo, hi = job.efa
            spec["efa"] = {
                "min": lo, "max": hi, "items": job.model_vars,
                "rotation": ROTATIONS[job.rotation][0], "orthogonal": job.rotation_orthogonal,
                "epsilon": {str(k): geomin_epsilon(job, k) for k in range(lo, hi + 1)},
                "gamma": job.rotation_value if job.rotation == "OBLIMIN" else None,
                "parallel": 100, "seed": 12345,
            }
        if "MODINDICES" in job.output:
            arg = job.output["MODINDICES"].split()
            try:
                spec["modindices"] = float(arg[0]) if arg else 10.0
            except ValueError:
                spec["modindices"] = 10.0
        job_json = os.path.join(tmp, "job.json")
        res_json = os.path.join(tmp, "result.json")
        with open(job_json, "w", encoding="utf-8") as fh:
            json.dump(spec, fh)
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        t0 = time.time()
        log_path = os.path.join(tmp, "r_log.txt")
        cmd = [rs, "--vanilla", resource_path("r", "engine.R"), job_json, res_json]
        log.info("starting R: %s", cmd)
        with open(log_path, "w", encoding="utf-8", errors="replace") as rlog:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=rlog, stderr=subprocess.STDOUT,
                                    creationflags=flags)
            last = None
            while proc.poll() is None:
                if cancel is not None and cancel.is_set():
                    _kill_tree(proc)
                    log.info("cancelled by the user")
                    raise Cancelled()
                if time.time() - t0 > timeout:
                    _kill_tree(proc)
                    raise EngineError("The analysis took too long and was stopped.")
                if progress is not None and os.path.isfile(progress_file):
                    try:
                        with open(progress_file) as fh:
                            parts = fh.read().split()
                        if len(parts) == 2 and parts != last:
                            last = parts
                            progress(int(parts[0]), int(parts[1]))
                    except (OSError, ValueError):
                        pass
                time.sleep(0.25)
        elapsed = time.time() - t0
        try:
            with open(log_path, encoding="utf-8", errors="replace") as fh:
                rtext = fh.read().strip()
        except OSError:
            rtext = ""
        log.info("R finished: exit code %s after %.1f s; result file: %s", proc.returncode, elapsed,
                 os.path.isfile(res_json))
        if rtext:
            log.info("R output:\n%s", rtext[-3000:])
        if not os.path.isfile(res_json):
            with open(log_path, encoding="utf-8", errors="replace") as fh:
                msg = fh.read().strip()
            if "lavaan" in msg and "there is no package" in msg:
                msg = "The R package 'lavaan' is not installed."
            raise EngineError("The computation engine (R) stopped unexpectedly.\n" + msg[-2000:])
        with open(res_json, "r", encoding="utf-8") as fh:
            result = json.load(fh)
        result["elapsed"] = elapsed
        result["data_rows"] = int(len(df))
        if job.cluster:
            result["nclusters"] = int(df[job.cluster].nunique())
        err = result.get("error") or ""
        if job.cluster and "categorical" in err.lower() and "cluster" in err.lower():
            result["error"] = (
                "Cluster-corrected estimation (TYPE = COMPLEX) is not available for CATEGORICAL\n"
                f"variables in the installed lavaan version ({result.get('lavaan_version', '?')}).\n"
                "Options:\n"
                "  1. Treat the indicators as continuous: remove CATEGORICAL and use ESTIMATOR = MLR;\n"
                "     standard errors and chi-square are then corrected for clustering.\n"
                "  2. Keep CATEGORICAL with WLSMV and remove CLUSTER and TYPE = COMPLEX;\n"
                "     standard errors are then NOT corrected for clustering (report this as a limitation).\n"
                f"  (lavaan message: {err.strip()})")
        if job.split_half:
            result["split_half"] = {"half": job.split_half, "seed": job.split_seed}
        return result
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_input(text: str, input_dir: str, rscript: str | None = None) -> tuple[Job, dict]:
    job = parse_input(text)
    return job, run_job(job, input_dir, rscript)
