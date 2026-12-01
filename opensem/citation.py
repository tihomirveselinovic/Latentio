"""Citation texts for OpenSEM-Studio and lavaan.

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
    return (f"@software{{veselinovic{RELEASE_YEAR}opensem,\n"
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


def methods_sentence(lavaan_version: str | None = None, r_version: str | None = None) -> str:
    last = AUTHOR.split(" ", 1)[1]
    lav = f"version {lavaan_version}; " if lavaan_version else ""
    r = f" in R (version {r_version})" if r_version else " in R"
    return (f"Models were estimated in {APP_NAME} (version {__version__}; {last}, {RELEASE_YEAR}), "
            f"which uses the lavaan package ({lav}Rosseel, 2012){r} for estimation.")
