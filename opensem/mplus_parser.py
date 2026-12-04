"""Parser for Mplus-style input files (.inp).

Turns an Mplus input into a Job description: data settings, variable settings,
analysis options, output options, and a lavaan model string.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SECTION_RE = re.compile(
    r"^[ \t]*(TITLE|DATA|VARIABLE|DEFINE|ANALYSIS|MODEL(?:[ \t]+[A-Za-z_][\w]*)?|OUTPUT|SAVEDATA|PLOT|MONTECARLO)[ \t]*:",
    re.IGNORECASE | re.MULTILINE,
)

ESTIMATORS = {"ML", "MLR", "MLM", "MLMV", "MLF", "WLS", "WLSM", "WLSMV", "ULS", "ULSMV", "GLS", "DWLS"}
ML_FAMILY = {"ML", "MLR", "MLM", "MLMV", "MLF"}
NUM_RE = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


class MplusSyntaxError(Exception):
    """Error in the input, reported Mplus-style."""

    def __init__(self, command: str, message: str):
        self.command = command.upper()
        self.message = message
        super().__init__(f"*** ERROR in {self.command} command\n  {message}")


@dataclass
class Job:
    title: str = ""
    data_file: str = ""
    data_type: str = "INDIVIDUAL"
    names: list[str] = field(default_factory=list)
    usevariables: list[str] = field(default_factory=list)
    categorical: list[str] = field(default_factory=list)
    missing: dict = field(default_factory=dict)  # {"ALL": [values]} or {VAR: [values]} or {"FLAG": "."}
    grouping: str = ""
    cluster: str = ""
    groups: dict = field(default_factory=dict)  # code -> label
    estimator: str = ""
    analysis_type: list[str] = field(default_factory=lambda: ["GENERAL"])
    output: dict = field(default_factory=dict)  # option -> argument
    model_lines: list[str] = field(default_factory=list)  # lavaan syntax lines
    model_vars: list[str] = field(default_factory=list)  # variable names referenced in MODEL
    latent: list[str] = field(default_factory=list)
    input_text: str = ""
    notes: list[str] = field(default_factory=list)
    define_ops: list = field(default_factory=list)
    defined_vars: list[str] = field(default_factory=list)
    bootstrap: int = 0
    bseed: int = 12345
    effects: list[dict] = field(default_factory=list)   # MODEL INDIRECT blocks
    new_params: list[str] = field(default_factory=list)  # MODEL CONSTRAINT NEW(...)
    labels: list[str] = field(default_factory=list)
    # exploratory factor analysis (TYPE = EFA min max)
    efa: tuple[int, int] | None = None
    rotation: str = "GEOMIN"
    rotation_orthogonal: bool = False
    rotation_value: float | None = None   # GEOMIN epsilon / OBLIMIN gamma
    split_half: int = 0                   # 0 = whole sample, 1 or 2 = random half (Latentio extension)
    split_seed: int = 12345
    rotation_given: bool = False

    @property
    def ci_type(self) -> str:
        """'' (none), 'SYMMETRIC', 'BOOTSTRAP' (percentile) or 'BCBOOTSTRAP'."""
        if "CINTERVAL" not in self.output:
            return ""
        arg = self.output["CINTERVAL"].upper().strip()
        return arg if arg in ("BOOTSTRAP", "BCBOOTSTRAP") else "SYMMETRIC"

    @property
    def lavaan_model(self) -> str:
        return "\n".join(self.model_lines)

    def resolved_estimator(self) -> str:
        if self.estimator:
            return self.estimator
        if self.categorical:
            return "WLSMV"
        return "MLR" if "COMPLEX" in self.analysis_type else "ML"


# ----------------------------------------------------------------- helpers

def strip_comments(text: str) -> str:
    return "\n".join(line.split("!", 1)[0] for line in text.splitlines())


def split_sections(text: str) -> list[tuple[str, str]]:
    """Return [(SECTION NAME, body)] in order of appearance."""
    text = strip_comments(text)
    matches = list(SECTION_RE.finditer(text))
    sections = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        name = re.sub(r"\s+", " ", m.group(1).strip()).upper()
        sections.append((name, text[start:end]))
    return sections


def split_statements(body: str) -> list[str]:
    return [s for s in (part.strip() for part in body.split(";")) if s]


def parse_option(statement: str) -> tuple[str, str]:
    """'NAMES ARE x1-x9' / 'FILE = a.dat' / 'FILE IS a.dat' -> (KEY, value)."""
    m = re.match(r"^\s*([A-Za-z][\w]*(?:\s+[A-Za-z][\w]*)?)\s*(?:=|\s+IS\s+|\s+ARE\s+)\s*(.*)$", statement,
                 re.IGNORECASE | re.DOTALL)
    if not m:
        # options without value (e.g. OUTPUT: STANDARDIZED)
        return statement.strip().upper(), ""
    return m.group(1).strip().upper(), m.group(2).strip()


_VARLIST_TOKEN = re.compile(r"^[A-Za-z_][\w.]*(-[A-Za-z_][\w.]*)?$")


def unknown_option(section: str, key: str, statement: str):
    """Error for an unknown option; a bare list of names gets a clearer message."""
    toks = statement.split()
    if ("=" not in statement and not re.search(r"\s(IS|ARE)\s", f" {statement} ", re.I) and len(toks) >= 2
            and all(_VARLIST_TOKEN.match(t) for t in toks)):
        line = " ".join(toks)
        raise MplusSyntaxError(section, f'The line "{line}" in the {section} command looks like a list of variable '
                               "names. Were variables inserted at the wrong place? Variable lists belong in "
                               "VARIABLE: USEVARIABLES = ...; or in a MODEL statement. Delete or move the line.")
    raise MplusSyntaxError(section, f"Option {key} is not supported yet.")


def _split_range(token: str):
    m = re.match(r"^([A-Za-z_#][\w.#]*?)\s*-\s*([A-Za-z_#][\w.#]*)$", token)
    return (m.group(1), m.group(2)) if m else None


def expand_list(tokens: list[str], ordered: list[str] | None = None) -> list[str]:
    """Expand Mplus lists with ranges (x1-x9). Ranges use the order of `ordered`
    when both ends are in it, otherwise numeric suffix patterns."""
    ordered_up = [o.upper() for o in (ordered or [])]
    out: list[str] = []
    for tok in tokens:
        tok = tok.upper()
        rng = _split_range(tok)
        if rng is None:
            out.append(tok)
            continue
        a, b = rng
        if a in ordered_up and b in ordered_up:
            i, j = ordered_up.index(a), ordered_up.index(b)
            if i > j:
                raise MplusSyntaxError("VARIABLE", f"Invalid range {tok}: {a} comes after {b}.")
            out.extend(ordered_up[i:j + 1])
            continue
        ma = re.match(r"^(.*?)(\d+)$", a)
        mb = re.match(r"^(.*?)(\d+)$", b)
        if ma and mb and ma.group(1) == mb.group(1) and int(ma.group(2)) <= int(mb.group(2)):
            pre = ma.group(1)
            out.extend(f"{pre}{k}" for k in range(int(ma.group(2)), int(mb.group(2)) + 1))
            continue
        raise MplusSyntaxError("VARIABLE", f"Cannot expand the list {tok}.")
    return out


def tokenize_list(value: str) -> list[str]:
    """Tokens of a variable list; joins 'x1 - x9' into 'x1-x9'."""
    value = re.sub(r"\s*-\s*(?=[A-Za-z_#])", "-", value.strip())
    return [t for t in re.split(r"[\s,]+", value) if t]


# ----------------------------------------------------------------- sections

def parse_data(body: str, job: Job):
    for st in split_statements(body):
        key, val = parse_option(st)
        if key == "FILE":
            job.data_file = val.strip().strip('"').strip("'")
        elif key == "TYPE":
            t = val.upper().split()
            job.data_type = t[0] if t else "INDIVIDUAL"
            if job.data_type != "INDIVIDUAL":
                raise MplusSyntaxError("DATA", f"TYPE = {val} is not supported yet. Use individual (raw) data.")
        elif key in ("NOBSERVATIONS", "LISTWISE", "FORMAT"):
            if key == "LISTWISE" and val.upper() == "ON":
                job.notes.append("LISTWISE = ON")
        else:
            try:
                unknown_option("DATA", key, st)
            except MplusSyntaxError as e:
                if "looks like a list" in e.message:
                    raise
                raise MplusSyntaxError("DATA", f"Unknown option: {key}")


def parse_missing(val: str, job: Job):
    v = val.strip()
    if v in (".", "*") or v.upper() == "BLANK":
        job.missing = {"FLAG": v.upper()}
        return
    for m in re.finditer(r"([^\s(]+(?:\s*-\s*[^\s(]+)?)\s*\(([^)]*)\)", v):
        vars_part, vals_part = m.group(1), m.group(2)
        values = []
        for t in re.split(r"[\s,]+", vals_part.strip()):
            if not t:
                continue
            rng = re.match(r"^([+-]?\d+)\s*-\s*([+-]?\d+)$", t)
            if rng and not t.startswith("-"):
                values.extend(float(x) for x in range(int(rng.group(1)), int(rng.group(2)) + 1))
            else:
                try:
                    values.append(float(t))
                except ValueError:
                    raise MplusSyntaxError("VARIABLE", f"Invalid missing value code: {t}")
        if vars_part.upper() == "ALL":
            job.missing["ALL"] = values
        else:
            for name in expand_list(tokenize_list(vars_part), job.names):
                job.missing[name] = values
    if not job.missing:
        raise MplusSyntaxError("VARIABLE", f"Cannot read MISSING = {val}")


def parse_variable(body: str, job: Job):
    pending_missing = None
    for st in split_statements(body):
        key, val = parse_option(st)
        if key == "NAMES":
            job.names = expand_list(tokenize_list(val))
        elif key in ("USEVARIABLES", "USEVARIABLE", "USEV"):
            job.usevariables = expand_list(tokenize_list(val), job.names)
        elif key in ("CATEGORICAL", "CATEGORIC"):
            job.categorical = expand_list(tokenize_list(val), job.usevariables or job.names)
        elif key == "MISSING":
            pending_missing = val
        elif key == "GROUPING":
            m = re.match(r"^\s*([^\s(]+)\s*\((.*)\)\s*$", val, re.DOTALL)
            if not m:
                raise MplusSyntaxError("VARIABLE", "GROUPING must look like: GROUPING = sex (1 = male 2 = female);")
            job.grouping = m.group(1).upper()
            for g in re.finditer(r"([+-]?\d+(?:\.\d+)?)\s*=\s*([A-Za-z_][\w]*)", m.group(2)):
                job.groups[g.group(1)] = g.group(2).upper()
        elif key == "CLUSTER":
            names = tokenize_list(val)
            if len(names) != 1:
                raise MplusSyntaxError("VARIABLE", "Only one CLUSTER variable is supported (single-level TYPE = COMPLEX).")
            job.cluster = names[0].upper()
        elif key in ("IDVARIABLE", "AUXILIARY"):
            pass
        else:
            unknown_option("VARIABLE", key, st)
    if pending_missing is not None:
        parse_missing(pending_missing, job)


def parse_analysis(body: str, job: Job):
    for st in split_statements(body):
        key, val = parse_option(st)
        if key == "ESTIMATOR":
            est = val.upper().strip()
            if est == "BAYES":
                raise MplusSyntaxError("ANALYSIS", "ESTIMATOR = BAYES is not supported yet.")
            if est not in ESTIMATORS:
                raise MplusSyntaxError("ANALYSIS", f"Unknown estimator: {val}")
            job.estimator = est
        elif key == "TYPE":
            types = val.upper().split()
            if "EFA" in types:
                i = types.index("EFA")
                nums = types[i + 1:i + 3]
                if len(nums) != 2 or not all(n.isdigit() for n in nums):
                    raise MplusSyntaxError("ANALYSIS", "Write TYPE = EFA with the smallest and the largest number of "
                                           "factors, e.g. TYPE = EFA 1 4;")
                lo, hi = int(nums[0]), int(nums[1])
                if lo < 1 or hi < lo:
                    raise MplusSyntaxError("ANALYSIS", "TYPE = EFA needs 1 <= first number <= second number.")
                if hi > 15:
                    raise MplusSyntaxError("ANALYSIS", "TYPE = EFA: at most 15 factors.")
                job.efa = (lo, hi)
                types = types[:i + 1] + types[i + 3:]
            job.analysis_type = types
            unsupported = [t for t in types if t not in ("GENERAL", "MISSING", "H1", "COMPLEX", "EFA")]
            if unsupported:
                raise MplusSyntaxError("ANALYSIS", f"TYPE = {' '.join(unsupported)} is not supported in this version.")
        elif key == "BOOTSTRAP":
            m = re.match(r"^\s*(\d+)", val)
            if not m:
                raise MplusSyntaxError("ANALYSIS", "BOOTSTRAP needs a number of draws, e.g. BOOTSTRAP = 5000;")
            job.bootstrap = int(m.group(1))
            if "RESIDUAL" in val.upper():
                raise MplusSyntaxError("ANALYSIS", "Residual bootstrap is not supported yet; use BOOTSTRAP = n;")
            if job.bootstrap < 10:
                raise MplusSyntaxError("ANALYSIS", "BOOTSTRAP must be at least 10 (5000 is recommended).")
        elif key == "BSEED":
            try:
                job.bseed = int(val)
            except ValueError:
                raise MplusSyntaxError("ANALYSIS", "BSEED must be a whole number.")
        elif key == "ROTATION":
            _parse_rotation(val, job)
        elif key == "SPLITHALF":
            m = re.match(r"^\s*([12])\s*(?:\(\s*(\d+)\s*\))?\s*$", val)
            if not m:
                raise MplusSyntaxError("ANALYSIS", "Write SPLITHALF = 1; or SPLITHALF = 2; (optionally with a seed: "
                                       "SPLITHALF = 1 (12345);)")
            job.split_half = int(m.group(1))
            if m.group(2):
                job.split_seed = int(m.group(2))
        elif key in ("ITERATIONS", "CONVERGENCE", "PARAMETERIZATION", "INFORMATION", "MODEL"):
            job.notes.append(f"ANALYSIS option {key} = {val} ignored")
        else:
            unknown_option("ANALYSIS", key, st)


ROTATIONS = {  # Mplus name -> (lavaan name, can be orthogonal, default orthogonal)
    "GEOMIN": ("geomin", True, False),
    "QUARTIMIN": ("quartimin", False, False),
    "OBLIMIN": ("oblimin", True, False),
    "CF-VARIMAX": ("cf-varimax", True, False),
    "CF-QUARTIMAX": ("cf-quartimax", True, False),
    "VARIMAX": ("varimax", True, True),
    "PROMAX": ("promax", False, False),
}


def _parse_rotation(val: str, job: Job):
    m = re.match(r"^\s*([A-Za-z-]+)\s*(?:\(\s*([^)]*)\))?\s*$", val)
    if not m or m.group(1).upper() not in ROTATIONS:
        raise MplusSyntaxError("ANALYSIS", f"ROTATION = {val.strip()} is not supported. Available: "
                               + ", ".join(ROTATIONS) + ".")
    name = m.group(1).upper()
    _, can_orth, orth = ROTATIONS[name]
    value = None
    for tok in (m.group(2) or "").upper().split():
        if tok == "ORTHOGONAL":
            if not can_orth:
                raise MplusSyntaxError("ANALYSIS", f"{name} cannot be ORTHOGONAL.")
            orth = True
        elif tok == "OBLIQUE":
            if name in ("VARIMAX",):
                raise MplusSyntaxError("ANALYSIS", "VARIMAX is always orthogonal.")
            orth = False
        else:
            try:
                value = float(tok)
            except ValueError:
                raise MplusSyntaxError("ANALYSIS", f"Cannot read ROTATION = {val.strip()}")
    if value is not None and name not in ("GEOMIN", "OBLIMIN"):
        raise MplusSyntaxError("ANALYSIS", f"A value can be given only for GEOMIN (epsilon) and OBLIMIN (gamma).")
    if name == "GEOMIN" and value is not None and not 0 < value <= 0.01:
        raise MplusSyntaxError("ANALYSIS", "GEOMIN epsilon must be greater than 0 and at most 0.01.")
    job.rotation, job.rotation_orthogonal, job.rotation_value = name, orth, value
    job.rotation_given = True


def geomin_epsilon(job: Job, nfactors: int) -> float:
    """Mplus default: .0001 for 2 factors, .001 for 3, .01 for 4 or more."""
    if job.rotation_value is not None:
        return job.rotation_value
    return 0.0001 if nfactors <= 2 else (0.001 if nfactors == 3 else 0.01)


def parse_output(body: str, job: Job):
    text = strip_comments(body).replace(";", " ")
    for m in re.finditer(r"([A-Za-z][\w]*)\s*(\(([^)]*)\))?", text):
        opt = m.group(1).upper()
        arg = (m.group(3) or "").strip()
        aliases = {"STAND": "STANDARDIZED", "STANDARDIZED": "STANDARDIZED", "MOD": "MODINDICES",
                   "MODINDICES": "MODINDICES", "SAMP": "SAMPSTAT", "SAMPSTAT": "SAMPSTAT",
                   "CINT": "CINTERVAL", "CINTERVAL": "CINTERVAL", "RESIDUAL": "RESIDUAL",
                   "TECH1": "TECH1", "TECH4": "TECH4"}
        if opt in ("STDYX", "STDY", "STD"):  # Mplus 8 short forms for one standardization
            prev = job.output.get("STANDARDIZED", None)
            kinds = set(prev.split()) if prev else set()
            job.output["STANDARDIZED"] = " ".join(sorted(kinds | {opt}))
            continue
        key = next((v for k, v in aliases.items() if opt.startswith(k)), None)
        if key is None:
            job.notes.append(f"OUTPUT option {opt} ignored")
            continue
        job.output[key] = arg


# ----------------------------------------------------------------- MODEL command

KEYWORDS = {"BY", "ON", "WITH", "PON", "PWITH"}
TOKEN_RE = re.compile(r"\[|\]|\([^)]*\)|[^\s\[\]()]+")


@dataclass
class Term:
    name: str
    fixed: str | None = None   # value when @
    free: bool = False         # bare *
    start: str | None = None   # value when *v
    label: str | None = None


def _parse_term(tok: str, ordered: list[str]) -> list[Term]:
    """'x1', 'x1*', 'x1*0.5', 'x1@1', 'x1-x3@0' -> Terms."""
    m = re.match(r"^([^*@]+)(?:([*@])(.*))?$", tok)
    if not m:
        raise MplusSyntaxError("MODEL", f"Cannot read '{tok}'.")
    names = expand_list([m.group(1)], ordered)
    mod, val = m.group(2), (m.group(3) or "")
    terms = []
    for n in names:
        t = Term(n)
        if mod == "@":
            if not NUM_RE.match(val):
                raise MplusSyntaxError("MODEL", f"'@' must be followed by a number in '{tok}'.")
            t.fixed = val
        elif mod == "*":
            if val == "":
                t.free = True
            elif NUM_RE.match(val):
                t.start = val
            else:
                raise MplusSyntaxError("MODEL", f"'*' must be followed by a number in '{tok}'.")
        terms.append(t)
    return terms


def _lines_tokens(statement: str):
    """Tokens of a statement grouped by line; modifiers written apart ('x1 @1') are joined."""
    lines = []
    for line in statement.splitlines():
        toks = TOKEN_RE.findall(line)
        joined: list[str] = []
        for t in toks:
            if t[0] in "*@" and joined and joined[-1] not in ("[", "]") and not joined[-1].startswith("("):
                joined[-1] += t
            elif re.match(r"^-[A-Za-z_]", t) and joined:
                joined[-1] += t
            elif joined and joined[-1].endswith("-") and re.match(r"^[A-Za-z_]", t):
                joined[-1] += t
            else:
                joined.append(t)
        if joined:
            lines.append(joined)
    return lines


def _apply_labels(terms: list[Term], label_tok: str | None):
    if not label_tok:
        return
    lab = label_tok.strip()[1:-1].strip().upper()
    if not lab:
        return
    labels = lab.split()
    if len(labels) == 1 and _split_range(labels[0]) and len(terms) > 1:
        labels = expand_list(labels)
    if len(labels) == 1:
        lab1 = labels[0]
        if lab1.isdigit():
            lab1 = f"EQ{lab1}"
        for t in terms:
            t.label = lab1
    elif len(labels) == len(terms):
        for t, l in zip(terms, labels):
            t.label = f"EQ{l}" if l.isdigit() else l
    else:
        raise MplusSyntaxError("MODEL", f"Number of labels in {label_tok} does not match the number of parameters.")


def _lav_terms(terms: list[Term], target: str | None = None) -> list[str]:
    """lavaan right-hand side pieces for a list of Terms (target overrides the name)."""
    out = []
    for t in terms:
        name = target or t.name
        if t.fixed is not None:
            out.append(f"{t.fixed}*{name}")
        elif t.free:
            out.append(f"NA*{name}")
        else:
            out.append(name)
        if t.start is not None:
            out.append(f"start({t.start})*{name}")
        if t.label is not None:
            out.append(f"{t.label}*{name}")
    return out


class ModelTranslator:
    def __init__(self, ordered_vars: list[str], autolabel: bool = False):
        self.ordered = [v.upper() for v in ordered_vars]
        self.autolabel = autolabel
        self.regressions: list[tuple[str, str, str | None]] = []  # (y, x, label)
        self.labels: list[str] = []
        self.lines: list[str] = []
        self.latent: list[str] = []
        self.referenced: list[str] = []

    def _ref(self, names):
        for n in names:
            if n not in self.referenced:
                self.referenced.append(n)

    def translate(self, body: str) -> list[str]:
        for st in split_statements(body):
            self._statement(st)
        return self.lines

    def _statement(self, st: str):
        lines = _lines_tokens(st)
        flat = [t for line in lines for t in line]
        if not flat:
            return
        upper = [t.upper() for t in flat]
        kw_idx = next((i for i, t in enumerate(upper) if t in KEYWORDS), None)
        if kw_idx is not None:
            self._relation(lines, upper[kw_idx], st)
        elif flat[0] == "[":
            self._means(lines, st)
        else:
            self._variances(lines, st)

    def _rhs_terms(self, lines, start_after_kw: bool):
        """Collect RHS terms line by line, applying end-of-line labels."""
        terms: list[Term] = []
        seen_kw = not start_after_kw
        for line in lines:
            line_terms: list[Term] = []
            label = None
            for tok in line:
                if not seen_kw:
                    if tok.upper() in KEYWORDS:
                        seen_kw = True
                    continue
                if tok.startswith("("):
                    label = tok
                    continue
                if label is not None:
                    raise MplusSyntaxError("MODEL", f"A label in parentheses must be the last thing on its line: "
                                           f"'{' '.join(line)}'. Put each labeled parameter on its own line.")
                line_terms.extend(_parse_term(tok, self.ordered))
            _apply_labels(line_terms, label)
            terms.extend(line_terms)
        return terms

    def _relation(self, lines, kw: str, st: str):
        lhs_tokens = []
        for line in lines:
            for tok in line:
                if tok.upper() in KEYWORDS:
                    break
                lhs_tokens.append(tok)
            else:
                continue
            break
        if not lhs_tokens:
            raise MplusSyntaxError("MODEL", f"Missing variable before {kw} in: {st.strip()}")
        lhs = expand_list(lhs_tokens, self.ordered)
        rhs = self._rhs_terms(lines, True)
        if not rhs:
            raise MplusSyntaxError("MODEL", f"Missing variables after {kw} in: {st.strip()}")
        if kw == "BY":
            for f in lhs:
                if f not in self.latent:
                    self.latent.append(f)
                self.lines.append(f"{f} =~ " + " + ".join(_lav_terms(rhs)))
            self._ref([t.name for t in rhs])
        elif kw == "ON":
            for y in lhs:
                terms = [self._reg_term(y, t) for t in rhs]
                self.lines.append(f"{y} ~ " + " + ".join(_lav_terms(terms)))
            self._ref(lhs + [t.name for t in rhs])
        elif kw == "WITH":
            for a in lhs:
                pieces = _lav_terms([t for t in rhs if t.name != a])
                if pieces:
                    self.lines.append(f"{a} ~~ " + " + ".join(pieces))
            self._ref(lhs + [t.name for t in rhs])
        elif kw in ("PON", "PWITH"):
            if len(lhs) != len(rhs):
                raise MplusSyntaxError("MODEL", f"{kw} needs the same number of variables on both sides.")
            op = "~" if kw == "PON" else "~~"
            for a, t in zip(lhs, rhs):
                if kw == "PON":
                    t = self._reg_term(a, t)
                self.lines.append(f"{a} {op} " + " + ".join(_lav_terms([t])))
            self._ref(lhs + [t.name for t in rhs])

    def _reg_term(self, y: str, t: Term) -> Term:
        """Copy of a regression term; gets an automatic label when effects are requested."""
        t = Term(t.name, t.fixed, t.free, t.start, t.label)
        if t.label is None and self.autolabel:
            t.label = f"B__{y}__{t.name}"
        self.regressions.append((y, t.name, t.label))
        return t

    def _variances(self, lines, st: str):
        terms = self._rhs_terms(lines, False)
        for t in terms:
            self.lines.append(f"{t.name} ~~ " + " + ".join(_lav_terms([t])))
        self._ref([t.name for t in terms])

    def _means(self, lines, st: str):
        # tokens between [ and ], label after ]
        for line in lines:
            inside = False
            line_terms: list[Term] = []
            label = None
            for tok in line:
                if tok == "[":
                    inside = True
                elif tok == "]":
                    inside = False
                elif tok.startswith("("):
                    label = tok
                elif inside:
                    line_terms.extend(self._mean_term(tok))
                else:
                    raise MplusSyntaxError("MODEL", f"Unexpected '{tok}' outside brackets in: {st.strip()}")
            _apply_labels(line_terms, label)
            for t in line_terms:
                if "$" in t.name:
                    var, th = t.name.split("$", 1)
                    pieces = _lav_terms([t], f"t{th}")
                    self.lines.append(f"{var} | " + " + ".join(pieces))
                    self._ref([var])
                else:
                    pieces = _lav_terms([t], "1")
                    self.lines.append(f"{t.name} ~ " + " + ".join(pieces))
                    self._ref([t.name])

    def _mean_term(self, tok: str) -> list[Term]:
        m = re.match(r"^([^*@$]+)\$(\d+)(.*)$", tok)
        if m:
            t = _parse_term(f"TMP{m.group(3)}", [])[0]
            t.name = f"{m.group(1).upper()}${m.group(2)}"
            return [t]
        return _parse_term(tok, self.ordered)


# ----------------------------------------------------------------- top level

def extract_data_info(text: str) -> tuple[str, list[str]]:
    """DATA: FILE and VARIABLE: NAMES only, even when the rest of the input cannot be read yet."""
    file, names = "", []
    for name, body in split_sections(text):
        for st in split_statements(body):
            key, val = parse_option(st)
            try:
                if name == "DATA" and key == "FILE":
                    file = val.strip().strip('"').strip("'")
                elif name == "VARIABLE" and key == "NAMES":
                    names = expand_list(tokenize_list(val))
            except MplusSyntaxError:
                pass
    return file, names


def parse_input(text: str) -> Job:
    from .define import parse_define
    job = Job(input_text=text)
    sections = split_sections(text)
    if not sections:
        raise MplusSyntaxError("INPUT", "No commands found. An input needs at least DATA, VARIABLE and MODEL.")
    inline_cmd = re.compile(r"\b(TITLE|DATA|VARIABLE|DEFINE|ANALYSIS|MODEL|OUTPUT|SAVEDATA|PLOT)\s*:", re.I)
    for name, body in sections:
        if name != "TITLE":
            m = inline_cmd.search(body)
            if m:
                raise MplusSyntaxError(name, f"The command {m.group(1).upper()}: must start on a new line.")
    seen = {}
    model_bodies, indirect_bodies, constraint_bodies, define_body = [], [], [], None
    for name, body in sections:
        if name == "TITLE":
            job.title = " ".join(body.split())
        elif name == "DATA":
            parse_data(body, job)
        elif name == "VARIABLE":
            parse_variable(body, job)
        elif name == "DEFINE":
            define_body = body
        elif name == "ANALYSIS":
            parse_analysis(body, job)
        elif name == "OUTPUT":
            parse_output(body, job)
        elif name == "MODEL":
            model_bodies.append(body)
        elif name == "MODEL INDIRECT":
            indirect_bodies.append(body)
        elif name == "MODEL CONSTRAINT":
            constraint_bodies.append(body)
        elif name.split()[0] == "MODEL":
            raise MplusSyntaxError(name, f"{name} is not supported in this version.")
        elif name in ("SAVEDATA", "PLOT"):
            job.notes.append(f"{name} command ignored")
        else:
            raise MplusSyntaxError(name, f"The {name} command is not supported yet.")
        seen[name] = True
    if "DATA" not in seen or not job.data_file:
        raise MplusSyntaxError("DATA", "FILE is missing. Example: DATA: FILE = mydata.xlsx;")
    if define_body is not None:
        job.define_ops = parse_define(define_body, job.names or job.usevariables)
        job.defined_vars = [op[1] for op in job.define_ops if op[0] == "assign"]
    if job.efa:
        return _finish_efa(job, model_bodies, indirect_bodies, constraint_bodies)
    if job.rotation_given:
        raise MplusSyntaxError("ANALYSIS", "ROTATION is used only with TYPE = EFA.")
    if not model_bodies:
        raise MplusSyntaxError("MODEL", "The MODEL command is missing.")
    ordered = job.usevariables or job.names
    tr = ModelTranslator(ordered, autolabel=bool(indirect_bodies))
    for body in model_bodies:
        tr.translate(body)
    job.model_lines = tr.lines
    job.latent = tr.latent
    job.model_vars = [v for v in tr.referenced if v not in tr.latent]
    job.labels = sorted({m.group(1) for line in tr.lines
                         for m in re.finditer(r"(?<![\w.])([A-Z_][\w]*)\*", line)
                         if m.group(1) not in ("NA",) and not m.group(1).startswith("START")})
    if indirect_bodies:
        if job.grouping:
            raise MplusSyntaxError("MODEL INDIRECT", "MODEL INDIRECT with GROUPING is coming in the next version.")
        for body in indirect_bodies:
            parse_indirect(body, tr, job)
    for body in constraint_bodies:
        parse_constraint(body, job)
    if job.estimator and job.categorical and job.estimator in ("MLM", "MLMV"):
        raise MplusSyntaxError("ANALYSIS", f"ESTIMATOR = {job.estimator} is not allowed with CATEGORICAL variables.")
    if job.bootstrap and job.resolved_estimator() in ("MLR", "MLM", "MLMV", "MLF", "WLSM"):
        raise MplusSyntaxError("ANALYSIS", f"BOOTSTRAP is not available with ESTIMATOR = {job.resolved_estimator()}. "
                               "Use ESTIMATOR = ML (or WLSMV for categorical outcomes); "
                               "bootstrap standard errors are already robust.")
    complex_ = "COMPLEX" in job.analysis_type
    if complex_ and not job.cluster:
        raise MplusSyntaxError("VARIABLE", "TYPE = COMPLEX requires a CLUSTER variable, e.g. CLUSTER = school;")
    if job.cluster and not complex_:
        raise MplusSyntaxError("ANALYSIS", "CLUSTER requires ANALYSIS: TYPE = COMPLEX;")
    if complex_:
        if job.resolved_estimator() == "ML":
            raise MplusSyntaxError("ANALYSIS", "ESTIMATOR = ML is not available with TYPE = COMPLEX. "
                                   "Use MLR (the default), which corrects for clustering.")
        if job.bootstrap:
            raise MplusSyntaxError("ANALYSIS", "BOOTSTRAP is not available with TYPE = COMPLEX.")
        if job.grouping:
            raise MplusSyntaxError("ANALYSIS", "TYPE = COMPLEX with GROUPING is coming in a later version.")
        if job.cluster in job.model_vars:
            raise MplusSyntaxError("VARIABLE", f"The CLUSTER variable {job.cluster} cannot be used in the MODEL.")
    if job.split_half and job.grouping:
        raise MplusSyntaxError("ANALYSIS", "SPLITHALF cannot be combined with GROUPING in this version.")
    if job.ci_type in ("BOOTSTRAP", "BCBOOTSTRAP") and not job.bootstrap:
        raise MplusSyntaxError("OUTPUT", f"CINTERVAL({job.ci_type}) requires ANALYSIS: BOOTSTRAP = n;")
    return job


def _finish_efa(job: Job, model_bodies, indirect_bodies, constraint_bodies) -> Job:
    if model_bodies or indirect_bodies or constraint_bodies:
        raise MplusSyntaxError("MODEL", "TYPE = EFA does not use a MODEL command: the factors are found from the data. "
                               "Remove MODEL, or remove TYPE = EFA to run a CFA/SEM.")
    items = list(job.usevariables)
    if not items:
        raise MplusSyntaxError("VARIABLE", "List the items for the EFA in USEVARIABLES, e.g. USEVARIABLES = y1-y12;")
    for bad, what in ((job.grouping, "GROUPING"), (job.cluster, "CLUSTER")):
        if bad:
            raise MplusSyntaxError("VARIABLE", f"{what} is not available with TYPE = EFA in this version.")
    if "COMPLEX" in job.analysis_type:
        raise MplusSyntaxError("ANALYSIS", "TYPE = COMPLEX EFA is not available in this version.")
    if job.bootstrap:
        raise MplusSyntaxError("ANALYSIS", "BOOTSTRAP is not available with TYPE = EFA.")
    if job.estimator and job.estimator not in ("ML", "MLR", "MLM", "MLMV", "WLSMV", "ULSMV", "ULS", "WLS"):
        raise MplusSyntaxError("ANALYSIS", f"ESTIMATOR = {job.estimator} is not available with TYPE = EFA.")
    if job.estimator and job.categorical and job.estimator in ("MLM", "MLMV", "ML", "MLR"):
        raise MplusSyntaxError("ANALYSIS", f"ESTIMATOR = {job.estimator} is not available for an EFA with CATEGORICAL "
                               "items in this version; use WLSMV (the default).")
    for c in job.categorical:
        if c not in items:
            raise MplusSyntaxError("VARIABLE", f"CATEGORICAL variable {c} is not in USEVARIABLES.")
    nmax = job.efa[1]
    p = len(items)
    if p < 3:
        raise MplusSyntaxError("VARIABLE", "An EFA needs at least 3 variables.")
    # degrees of freedom of an EFA with m factors: ((p - m)^2 - (p + m)) / 2 must be >= 0
    if ((p - nmax) ** 2 - (p + nmax)) < 0:
        raise MplusSyntaxError("ANALYSIS", f"Too many factors for {p} variables: an EFA with {nmax} factors is not "
                               "identified. Lower the second number in TYPE = EFA.")
    for opt in list(job.output):
        if opt not in ("SAMPSTAT",):
            job.notes.append(f"OUTPUT option {opt} is not used with TYPE = EFA")
    job.model_vars = items
    return job


# ----------------------------------------------------------------- MODEL INDIRECT

def _paths(edges: dict, x: str, y: str, limit: int = 2000) -> list[list[str]]:
    """All directed paths x -> ... -> y with at least one mediator. edges[u] = [v...] means u -> v."""
    out, stack = [], [(x, [x])]
    while stack:
        u, path = stack.pop()
        for v in edges.get(u, []):
            if v in path:
                continue
            if v == y:
                if len(path) > 1:
                    out.append(path + [v])
                continue
            stack.append((v, path + [v]))
            if len(out) > limit:
                raise MplusSyntaxError("MODEL INDIRECT", "Too many indirect paths; specify them with IND m x;")
    return sorted(out, key=lambda p: (len(p), p))


def parse_indirect(body: str, tr: "ModelTranslator", job: Job):
    edges: dict[str, list[str]] = {}
    label = {}
    for y, x, lab in tr.regressions:
        edges.setdefault(x, [])
        if y not in edges[x]:
            edges[x].append(y)
        label[(x, y)] = lab
    known = set(tr.referenced) | set(tr.latent)
    lines = []
    count = len([l for l in job.model_lines if l.startswith("IND__")])

    def product(path):
        return "*".join(label[(path[i], path[i + 1])] for i in range(len(path) - 1))

    for st in split_statements(body):
        toks = expand_list(st.upper().split(), tr.ordered)
        if len(toks) < 3 or toks[1] not in ("IND", "VIA"):
            raise MplusSyntaxError("MODEL INDIRECT", f"Use 'y IND x;', 'y IND m x;' or 'y VIA m x;' (got: {st.strip()})")
        if "MOD" in toks:
            raise MplusSyntaxError("MODEL INDIRECT", "MOD (moderated indirect effects) is not supported yet; "
                                   "use DEFINE and MODEL CONSTRAINT instead.")
        y, kw, rest = toks[0], toks[1], toks[2:]
        for v in [y] + rest:
            if v not in known:
                raise MplusSyntaxError("MODEL INDIRECT", f"Unknown variable {v}; it does not appear in MODEL.")
        x = rest[-1]
        count += 1
        k = count
        block = {"kind": kw, "x": x, "y": y, "via": None, "total": None, "total_ind": None,
                 "specific": [], "direct": None}
        if kw == "IND" and len(rest) > 1:
            path = [x] + list(reversed(rest[:-1])) + [y]
            for a, b in zip(path, path[1:]):
                if (a, b) not in label:
                    raise MplusSyntaxError("MODEL INDIRECT", f"There is no path {b} ON {a} in the MODEL "
                                           f"(needed for {st.strip()}).")
            block["kind"] = "SPECIFIC"
            name = f"IND__{k}_1"
            lines.append(f"{name} := {product(path)}")
            block["specific"].append((path, name))
        else:
            paths = _paths(edges, x, y)
            if kw == "VIA":
                if len(rest) != 2:
                    raise MplusSyntaxError("MODEL INDIRECT", "Use VIA with one mediator: y VIA m x;")
                block["via"] = rest[0]
                paths = [p for p in paths if rest[0] in p[1:-1]]
            if not paths:
                raise MplusSyntaxError("MODEL INDIRECT", f"There is no indirect path from {x} to {y} in the MODEL.")
            for i, p in enumerate(paths, 1):
                name = f"IND__{k}_{i}"
                lines.append(f"{name} := {product(p)}")
                block["specific"].append((p, name))
            ti = f"IND__{k}_TIND"
            lines.append(f"{ti} := " + " + ".join(n for _, n in block["specific"]))
            block["total_ind"] = ti
            if kw == "IND":
                if (x, y) in label:
                    d = f"IND__{k}_DIR"
                    lines.append(f"{d} := {label[(x, y)]}")
                    block["direct"] = d
                    tot = f"IND__{k}_TOT"
                    lines.append(f"{tot} := {ti} + {d}")
                    block["total"] = tot
                else:
                    block["total"] = ti
        job.effects.append(block)
    job.model_lines.extend(lines)


# ----------------------------------------------------------------- MODEL CONSTRAINT

R_FUNCS = {"SQRT": "sqrt", "LOG": "log", "EXP": "exp", "ABS": "abs"}


def _constraint_expr(expr: str, allowed: set[str]) -> str:
    expr = expr.replace("**", "^")
    def repl(m):
        tok = m.group(0)
        if tok in R_FUNCS:
            return R_FUNCS[tok]
        if tok not in allowed:
            raise MplusSyntaxError("MODEL CONSTRAINT", f"Unknown parameter label: {tok}. "
                                   "Give the parameter a label in MODEL, e.g. y ON x (a);")
        return tok
    out = re.sub(r"[A-Z_][A-Z0-9_]*", repl, expr)
    if re.search(r"[^\sA-Za-z0-9_.+\-*/^()]", out):
        raise MplusSyntaxError("MODEL CONSTRAINT", f"Cannot read the expression: {expr}")
    return out


def parse_constraint(body: str, job: Job):
    allowed = set(job.labels)
    for st in split_statements(body):
        s = " ".join(st.split()).upper()
        m = re.match(r"^NEW\s*\((.*)\)$", s)
        if m:
            for tok in m.group(1).replace(",", " ").split():
                name = re.sub(r"[*@].*$", "", tok)
                for n in expand_list([name]):
                    if n in allowed:
                        raise MplusSyntaxError("MODEL CONSTRAINT", f"NEW parameter {n} has the same name as a label.")
                    job.new_params.append(n)
                    allowed.add(n)
            continue
        if s.startswith("LOOP") or s.startswith("PLOT"):
            raise MplusSyntaxError("MODEL CONSTRAINT", "LOOP and PLOT are not supported yet.")
        m = re.match(r"^(.+?)\s*(<=|>=|<|>|=)\s*(.+)$", s)
        if not m:
            raise MplusSyntaxError("MODEL CONSTRAINT", f"Cannot read: {st.strip()}")
        left, op, right = m.group(1).strip(), m.group(2), m.group(3).strip()
        if op == "=" and left in job.new_params:
            job.model_lines.append(f"{left} := {_constraint_expr(right, allowed)}")
        elif op == "=":
            job.model_lines.append(f"{_constraint_expr(left, allowed)} == {_constraint_expr(right, allowed)}")
        else:
            op = {"<=": "<", ">=": ">"}.get(op, op)
            job.model_lines.append(f"{_constraint_expr(left, allowed)} {op} {_constraint_expr(right, allowed)}")
    undefined = [n for n in job.new_params if not any(l.startswith(f"{n} :=") for l in job.model_lines)]
    if undefined:
        raise MplusSyntaxError("MODEL CONSTRAINT", "NEW parameter(s) without a definition: " + ", ".join(undefined))


def lavaan_missing_option(job: Job) -> str:
    est = job.resolved_estimator()
    if "LISTWISE = ON" in job.notes:
        return "listwise"
    if est in ("MLM", "MLMV"):
        return "listwise"
    return "ml" if est in ML_FAMILY else "pairwise"
