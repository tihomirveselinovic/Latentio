"""Citation texts for Latentio and lavaan.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import html

from . import APP_NAME, AUTHOR, PROJECT_URL, RELEASE_YEAR, __version__

LAVAAN_APA = ("Rosseel, Y. (2012). lavaan: An R package for structural equation modeling. "
              "Journal of Statistical Software, 48(2), 1–36. https://doi.org/10.18637/jss.v048.i02")
LAVAAN_APA_HTML = ("Rosseel, Y. (2012). lavaan: An R package for structural equation modeling. "
                   "<i>Journal of Statistical Software, 48</i>(2), 1–36. "
                   "https://doi.org/10.18637/jss.v048.i02")


def _apa_author() -> str:
    first, last = AUTHOR.split(" ", 1)
    return f"{last}, {first[0]}."


def apa_text() -> str:
    return (f"{_apa_author()} ({RELEASE_YEAR}). {APP_NAME} (Version {__version__}) [Computer software]. {PROJECT_URL}\n\n"
            + LAVAAN_APA)


def apa_html() -> str:
    return (f"<p>{html.escape(_apa_author())} ({RELEASE_YEAR}). <i>{APP_NAME}</i> "
            f"(Version {__version__}) [Computer software]. {PROJECT_URL}</p><p>{LAVAAN_APA_HTML}</p>")


def bibtex() -> str:
    first, last = AUTHOR.split(" ", 1)
    last_tex = last.replace("ć", "{\\'c}").replace("č", "{\\v{c}}").replace("š", "{\\v{s}}") \
                   .replace("ž", "{\\v{z}}").replace("đ", "{\\dj}")
    return (f"@software{{veselinovic{RELEASE_YEAR}latentio,\n"
            f"  author  = {{{last_tex}, {first}}},\n"
            f"  title   = {{{APP_NAME}}},\n"
            f"  version = {{{__version__}}},\n"
            f"  year    = {{{RELEASE_YEAR}}},\n"
            f"  url     = {{{PROJECT_URL}}},\n"
            f"  note    = {{Computer software}}\n"
            f"}}\n\n"
            "@article{rosseel2012lavaan,\n"
            "  author  = {Rosseel, Yves},\n"
            "  title   = {{lavaan}: An {R} Package for Structural Equation Modeling},\n"
            "  journal = {Journal of Statistical Software},\n"
            "  year    = {2012},\n"
            "  volume  = {48},\n"
            "  number  = {2},\n"
            "  pages   = {1--36},\n"
            "  doi     = {10.18637/jss.v048.i02}\n"
            "}\n")


def psych_apa(version: str | None, year: str | None) -> str:
    """APA reference of the R package psych (used for KMO and Bartlett's test in an EFA)."""
    y = year or "n.d."
    v = f" (R package version {version})" if version else " (R package)"
    return (f"Revelle, W. ({y}). psych: Procedures for psychological, psychometric, and personality research"
            f"{v}. Northwestern University. https://CRAN.R-project.org/package=psych")


def psych_apa_html(version: str | None, year: str | None) -> str:
    y = year or "n.d."
    v = f" (R package version {html.escape(version)})" if version else " (R package)"
    return (f"Revelle, W. ({html.escape(y)}). <i>psych: Procedures for psychological, psychometric, and personality "
            f"research</i>{v}. Northwestern University. https://CRAN.R-project.org/package=psych")


def psych_bibtex(version: str | None, year: str | None) -> str:
    return ("@manual{revelle_psych,\n"
            "  author  = {Revelle, William},\n"
            "  title   = {{psych}: Procedures for Psychological, Psychometric, and Personality Research},\n"
            "  organization = {Northwestern University},\n"
            + (f"  year    = {{{year}}},\n" if year else "")
            + (f"  note    = {{R package version {version}}},\n" if version else "")
            + "  url     = {https://CRAN.R-project.org/package=psych}\n"
            "}\n")


# Optional references for the methods of an EFA (DOIs checked; Bartlett 1950 and Yates 1987 without DOI)
EFA_METHOD_REFERENCES = [
    ("Bartlett, M. S. (1950). Tests of significance in factor analysis. British Journal of Statistical "
     "Psychology, 3(2), 77–85.",
     "Bartlett, M. S. (1950). Tests of significance in factor analysis. <i>British Journal of Statistical "
     "Psychology, 3</i>(2), 77–85."),
    ("Browne, M. W. (2001). An overview of analytic rotation in exploratory factor analysis. Multivariate "
     "Behavioral Research, 36(1), 111–150. https://doi.org/10.1207/S15327906MBR3601_05",
     "Browne, M. W. (2001). An overview of analytic rotation in exploratory factor analysis. <i>Multivariate "
     "Behavioral Research, 36</i>(1), 111–150. https://doi.org/10.1207/S15327906MBR3601_05"),
    ("Horn, J. L. (1965). A rationale and test for the number of factors in factor analysis. Psychometrika, "
     "30(2), 179–185. https://doi.org/10.1007/BF02289447",
     "Horn, J. L. (1965). A rationale and test for the number of factors in factor analysis. <i>Psychometrika, "
     "30</i>(2), 179–185. https://doi.org/10.1007/BF02289447"),
    ("Kaiser, H. F. (1974). An index of factorial simplicity. Psychometrika, 39(1), 31–36. "
     "https://doi.org/10.1007/BF02291575",
     "Kaiser, H. F. (1974). An index of factorial simplicity. <i>Psychometrika, 39</i>(1), 31–36. "
     "https://doi.org/10.1007/BF02291575"),
    ("Yates, A. (1987). Multivariate exploratory data analysis: A perspective on exploratory factor analysis. "
     "State University of New York Press.",
     "Yates, A. (1987). <i>Multivariate exploratory data analysis: A perspective on exploratory factor "
     "analysis</i>. State University of New York Press."),
]


def efa_methods_text() -> str:
    return "\n\n".join(t for t, _ in EFA_METHOD_REFERENCES)


def efa_methods_html() -> str:
    return "".join(f"<p>{h}</p>" for _, h in EFA_METHOD_REFERENCES)


def methods_sentence(lavaan_version: str | None = None, r_version: str | None = None,
                     psych_version: str | None = None, psych_year: str | None = None,
                     efa: bool = False) -> str:
    last = AUTHOR.split(" ", 1)[1]
    lav = f"version {lavaan_version}; " if lavaan_version else ""
    r = f" in R (version {r_version})" if r_version else " in R"
    text = (f"Models were estimated in {APP_NAME} (version {__version__}; {last}, {RELEASE_YEAR}), "
            f"which uses the lavaan package ({lav}Rosseel, 2012){r} for estimation.")
    if efa:
        pv = f"version {psych_version}; " if psych_version else ""
        text += (" The number of factors was examined with parallel analysis (Horn, 1965); "
                 f"the Kaiser-Meyer-Olkin measure (Kaiser, 1974) and Bartlett's test of sphericity (Bartlett, 1950) "
                 f"were computed with the R package psych ({pv}Revelle, {psych_year or 'n.d.'}).")
    return text
