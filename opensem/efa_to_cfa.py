"""Suggests a CFA model from an EFA solution. Nothing is run automatically: the
suggestion is shown to the researcher, who reviews and confirms it; only then is a
new CFA input created (and the researcher runs it).

Rules (shown in the dialog and as comments in the new input):
  - an item is placed on the factor with its largest absolute loading;
  - an item whose loadings are all below the threshold (default .40) is left out
    (kept as a comment in the input);
  - other loadings at or above the threshold are flagged as cross-loadings;
  - a factor with fewer than 3 items gets a warning.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from .mplus_parser import SECTION_RE, Job, split_statements, strip_comments

EXCLUDE = -1


@dataclass
class ItemSuggestion:
    item: str
    loadings: list[float]
    factor: int                      # 0-based factor index, or EXCLUDE
    notes: list[str] = field(default_factory=list)

    @property
    def best(self) -> int:
        return max(range(len(self.loadings)), key=lambda j: abs(self.loadings[j]))


def _fmt(v: float) -> str:
    s = f"{v:.3f}"
    return s.replace("0.", ".", 1) if abs(v) < 1 else s


def _thr(v: float) -> str:
    return f"{v:.2f}".replace("0.", ".", 1)


def suggest(items: list[str], loadings: list[list[float]], threshold: float = 0.40,
            factor_names: list[str] | None = None) -> list[ItemSuggestion]:
    k = len(loadings[0]) if loadings else 0
    names = factor_names or [f"F{j + 1}" for j in range(k)]
    out = []
    for item, row in zip(items, loadings):
        row = [float(v) if v is not None else 0.0 for v in row]
        s = ItemSuggestion(item, row, EXCLUDE)
        best = s.best
        if abs(row[best]) >= threshold:
            s.factor = best
            cross = [j for j in range(k) if j != best and abs(row[j]) >= threshold]
            if cross:
                s.notes.append("cross-loading: " + ", ".join(f"{names[j]} {_fmt(row[j])}" for j in cross)
                               + " - decide where the item belongs")
            if row[best] < 0:
                s.notes.append("negative loading (reverse-worded item?)")
        else:
            s.notes.append(f"all loadings below {_thr(threshold)} (largest {_fmt(row[best])} on {names[best]})")
        out.append(s)
    return out


def factor_warnings(sugg: list[ItemSuggestion], factor_names: list[str]) -> list[str]:
    warns = []
    for j, name in enumerate(factor_names):
        n = sum(1 for s in sugg if s.factor == j)
        if n == 0:
            warns.append(f"{name} has no items; it is left out of the CFA.")
        elif n < 3:
            warns.append(f"{name} has only {n} item(s). A factor should have at least 3 items "
                         f"(with 2 items the model may not be identified).")
    return warns


_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,7}$")


def valid_factor_name(name: str) -> bool:
    return bool(_NAME_RE.match(name or ""))


def _raw_sections(text: str) -> dict[str, str]:
    """Section name -> raw body (comments kept)."""
    ms = list(SECTION_RE.finditer(text))
    out = {}
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        out[re.sub(r"\s+", " ", m.group(1).upper())] = text[m.end():end]
    return out


def _wrap(prefix: str, words: list[str], indent: int = 10, width: int = 78) -> list[str]:
    lines, cur = [], prefix
    for w in words:
        if len(cur) + 1 + len(w) > width and cur.strip():
            lines.append(cur)
            cur = " " * indent + w
        else:
            cur = (cur + " " + w) if cur.strip() else cur + w
    lines.append(cur)
    return lines


def build_cfa_input(job: Job, efa_input_text: str, efa_input_name: str, nfactors: int,
                    sugg: list[ItemSuggestion], factor_names: list[str], threshold: float,
                    use_other_half: bool) -> str:
    """The text of the new CFA input. Nothing is run."""
    used = [s for s in sugg if s.factor != EXCLUDE]
    excluded = [s for s in sugg if s.factor == EXCLUDE]
    items_used = [s.item for s in used]
    rot = job.rotation + (" (ORTHOGONAL)" if job.rotation_orthogonal and job.rotation != "VARIMAX" else "")
    raw = _raw_sections(efa_input_text)
    L: list[str] = []
    add = L.append
    add(f"TITLE:  CFA suggested from the {nfactors}-factor EFA ({job.rotation}) - review before running")
    add("! ------------------------------------------------------------------------------")
    add(f"! Suggested by Latentio from the EFA input {efa_input_name or '(untitled)'}:")
    add(f"!   {nfactors}-factor solution, {rot} rotation, estimator {job.resolved_estimator()},")
    if job.split_half:
        add(f"!   EFA on random half {job.split_half} of the cases (SPLITHALF = {job.split_half} ({job.split_seed})).")
    else:
        add("!   EFA on all cases. A CFA on the same data as the EFA overestimates the fit;")
        add("!   report this, or confirm the model in new data.")
    add(f"! Rules: each item is placed on the factor with its largest loading; items with all")
    add(f"! loadings below {_thr(threshold)} are left out; cross-loadings are marked. The researcher")
    add("! reviewed and confirmed this model. Check it again before you run it.")
    add("! ------------------------------------------------------------------------------")
    # DATA: copied as it was
    data_body = raw.get("DATA", "").strip("\n")
    add("DATA:" + (data_body if data_body.startswith((" ", "\t")) else " " + data_body))
    # VARIABLE: copied without USEVARIABLES / CATEGORICAL, which are rewritten for the CFA
    add("VARIABLE:")
    for st in split_statements(strip_comments(raw.get("VARIABLE", ""))):
        key = st.strip().split("=")[0].split()[0].upper() if st.strip() else ""
        if key.startswith("USEV") or key.startswith("CATEG"):
            continue
        add("        " + " ".join(st.split()) + ";")
    L += _wrap("        USEVARIABLES =", items_used + [], 23)
    L[-1] += ";"
    cat = [c for c in job.categorical if c in items_used]
    if cat:
        L += _wrap("        CATEGORICAL =", cat, 22)
        L[-1] += ";"
    if "DEFINE" in raw:
        add("DEFINE:" + raw["DEFINE"].rstrip("\n"))
    analysis = []
    if job.estimator:
        analysis.append(f"ESTIMATOR = {job.estimator};")
    if job.split_half and use_other_half:
        other = 3 - job.split_half
        analysis.append(f"SPLITHALF = {other} ({job.split_seed});   ! the half NOT used by the EFA")
    elif job.split_half:
        analysis.append(f"SPLITHALF = {job.split_half} ({job.split_seed});   ! same half as the EFA (fit is optimistic)")
    if analysis:
        add("ANALYSIS:")
        for a in analysis:
            add("        " + a)
    add("MODEL:")
    for j, name in enumerate(factor_names):
        members = [s for s in used if s.factor == j]
        if not members:
            continue
        for i, s in enumerate(members):
            head = f"        {name} BY " if i == 0 else " " * (len(name) + 12)
            end = ";" if i == len(members) - 1 else ""
            note = f"! EFA loading {_fmt(s.loadings[j])}"
            if s.factor != s.best:
                note += f" (moved by the researcher; largest loading {_fmt(s.loadings[s.best])})"
            elif s.notes:
                note += "; " + "; ".join(s.notes)
            add(f"{(head + s.item + end):<34}{note}")
    if excluded:
        add("        ! Left out of the CFA:")
        for s in excluded:
            why = "; ".join(s.notes) if s.notes else "excluded by the researcher"
            add(f"        !   {s.item}: {why}")
    add("OUTPUT: STANDARDIZED MODINDICES(3.84);")
    return "\n".join(L) + "\n"
