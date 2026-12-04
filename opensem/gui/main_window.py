"""Latentio main window.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import glob
import os
import threading
import re
import shutil
import sys
import traceback

from PySide6.QtCore import QMimeData, QObject, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QFileDialog, QGroupBox, QPlainTextEdit, QHBoxLayout, QHeaderView,
                               QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton, QSplitter,
                               QScrollArea, QStyle, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, AUTHOR, AUTHOR_EMAIL, PROJECT_URL, RELEASE_YEAR, __version__
from .. import citation
from ..applog import get_logger, log_dir
from ..data_io import FILE_FILTER, DataError, describe, read_data
from ..engine import Cancelled, EngineError, default_cores, find_rscript, resource_path, run_job
from ..mplus_parser import MplusSyntaxError, extract_data_info, parse_input
from ..output_mplus import format_error, format_output
from ..rscript import generate_r_script, suggested_file_name
from .editor import CodeEditor, mono_font
from .results import ResultView

NEW_TEMPLATE = """TITLE:    My analysis

DATA:     FILE = mydata.xlsx;    ! use File > Open data... to choose your data file

VARIABLE: USEVARIABLES = x1-x6;

ANALYSIS: ESTIMATOR = ML;

MODEL:
          f1 BY x1-x3;
          f2 BY x4-x6;

OUTPUT:   STANDARDIZED MODINDICES(10);
"""

SYNTAX_HELP = """
<h2>Latentio syntax (Mplus style)</h2>
<p>An input has commands that end with a colon. Each statement ends with a semicolon.
Text after <b>!</b> is a comment. Upper and lower case are the same.</p>
<h3>DATA</h3>
<pre>DATA: FILE = mydata.xlsx;      ! .xlsx, .sav, .csv, .txt, .dat</pre>
<p>Excel, SPSS and CSV files with names in the first row need no NAMES list.
Mplus .dat files (numbers only) need VARIABLE: NAMES.</p>
<h3>VARIABLE</h3>
<pre>NAMES = id gender x1-x9;       ! only for files without names
USEVARIABLES = x1-x9;          ! variables used in the analysis
CATEGORICAL = u1-u5;           ! ordinal / binary indicators
MISSING = ALL (-999);          ! or: x1 (9) x2 (99);  or: MISSING = .;</pre>
<h3>DEFINE</h3>
<pre>CENTER x w (GRANDMEAN);        ! subtract the mean
xw = x*w;                      ! interaction; also + - / ** and ( )
score = MEAN(y1-y5);           ! row mean (or SUM); missing if an item is missing
lx = LOG(x);                   ! LOG, LOG10, EXP, SQRT, ABS
STANDARDIZE x w;               ! z-scores</pre>
<p>New variables are used in the MODEL like any other variable (list them in USEVARIABLES).</p>
<h3>ANALYSIS</h3>
<pre>ESTIMATOR = MLR;               ! ML (default), MLR, MLM, MLMV, WLSMV, ULSMV, WLS, GLS, ULS
BOOTSTRAP = 5000;              ! bootstrap standard errors and confidence intervals
BSEED = 12345;                 ! seed, so that results can be repeated</pre>
<pre>TYPE = COMPLEX;                ! with VARIABLE: CLUSTER = school; (cluster-robust SEs, MLR)
SPLITHALF = 2 (12345);         ! Latentio: use random half 1 or 2 of the cases (seed in parentheses)</pre>
<p>Bootstrap uses all processor cores except one; progress is shown at the bottom of the window
and <b>Cancel</b> stops the analysis. BOOTSTRAP works with ML and WLSMV (not with MLR/MLM, as in Mplus).</p>
<p>With CATEGORICAL variables the default is WLSMV. With ML/MLR missing data are handled by FIML.</p>
<h3>Exploratory factor analysis (EFA)</h3>
<pre>VARIABLE: USEVARIABLES = y1-y12;   ! the items
ANALYSIS: TYPE = EFA 1 4;          ! solutions with 1, 2, 3 and 4 factors (no MODEL command)
          ROTATION = GEOMIN;       ! default (as in Mplus); also OBLIMIN, QUARTIMIN, PROMAX,
                                   ! VARIMAX, CF-VARIMAX, CF-QUARTIMAX; e.g. GEOMIN (ORTHOGONAL),
                                   ! GEOMIN (0.001) = epsilon, OBLIMIN (0.5) = gamma
          SPLITHALF = 1;           ! Latentio: use a random half of the cases (seed 12345);
                                   ! SPLITHALF = 2; uses the other half, e.g. for the CFA</pre>
<p>The output has the eigenvalues, parallel analysis, KMO and Bartlett's test, and for each solution the fit,
the rotated loadings (with * for p &lt; .05), factor correlations and residual variances.
The <b>Plots</b> tab shows the scree plot (<b>Save as PNG</b>). With CATEGORICAL items the EFA uses polychoric
correlations (WLSMV). GEOMIN epsilon is .0001 for 2 factors, .001 for 3 and .01 for 4 or more (as in Mplus).</p>
<p><b>From EFA to CFA:</b> after an EFA, the button <b>Suggest CFA model…</b> shows which factor each item
would belong to (largest loading; items below the threshold, .40 by default, are left out; cross-loadings and
factors with fewer than 3 items are marked). You review and change the placement, name the factors and press
<b>Create CFA input</b>. A new input opens; <b>nothing is run</b> until you press Run. If the EFA used
SPLITHALF = 1, the CFA can use the other half (SPLITHALF = 2).</p>
<h3>MODEL</h3>
<table border="0" cellpadding="3">
<tr><td><code>f1 BY x1-x3;</code></td><td>factor measured by x1, x2, x3 (first loading fixed at 1)</td></tr>
<tr><td><code>f1 BY x1* x2 x3; f1@1;</code></td><td>all loadings free, factor variance fixed at 1</td></tr>
<tr><td><code>y ON x1 x2;</code></td><td>regression of y on x1 and x2</td></tr>
<tr><td><code>x1 WITH x2;</code></td><td>covariance (residual covariance)</td></tr>
<tr><td><code>x1;</code></td><td>(residual) variance</td></tr>
<tr><td><code>[x1];</code> <code>[f1@0];</code></td><td>intercept / mean</td></tr>
<tr><td><code>[u1$1];</code></td><td>threshold of a categorical variable</td></tr>
<tr><td><code>x2@0.5</code></td><td>fix a parameter at a value</td></tr>
<tr><td><code>x2*0.5</code></td><td>free parameter with starting value</td></tr>
<tr><td><code>y ON x (b);</code></td><td>label; parameters with the same label are held equal</td></tr>
<tr><td><code>f BY x1 x2 x3 (1);</code></td><td>number in parentheses: all parameters on the line equal</td></tr>
</table>
<h3>MODEL INDIRECT</h3>
<table border="0" cellpadding="3">
<tr><td><code>y IND x;</code></td><td>total, total indirect, all specific indirect and direct effects of x on y</td></tr>
<tr><td><code>y IND m x;</code></td><td>one specific indirect effect x &rarr; m &rarr; y</td></tr>
<tr><td><code>y IND m2 m1 x;</code></td><td>serial path x &rarr; m1 &rarr; m2 &rarr; y</td></tr>
<tr><td><code>y VIA m x;</code></td><td>all indirect effects of x on y that go through m</td></tr>
</table>
<h3>MODEL CONSTRAINT</h3>
<pre>MODEL:  m ON x (a);  y ON m (b);
MODEL CONSTRAINT:
        NEW(ab diff);
        ab = a*b;                ! new parameter with SE and confidence interval
        diff = a - b;
        0 = a - b;               ! equality constraint
        a > 0;                   ! inequality constraint</pre>
<p>Functions: SQRT, LOG, EXP, ABS; power with **. Parameters must have labels in MODEL.</p>
<h3>OUTPUT</h3>
<pre>OUTPUT: STANDARDIZED MODINDICES(3.84) SAMPSTAT CINTERVAL;
OUTPUT: CINTERVAL(BOOTSTRAP);      ! percentile bootstrap intervals
OUTPUT: CINTERVAL(BCBOOTSTRAP);    ! bias-corrected bootstrap intervals</pre>
<h3>VARIABLE: GROUPING and CLUSTER</h3>
<pre>CLUSTER = school;              ! with ANALYSIS: TYPE = COMPLEX;
GROUPING = gender (1 = male 2 = female);   ! multiple-group model (invariance tests: version 0.4.0)</pre>
<h3>Results</h3>
<p>Each run opens a result tab with the <b>Output</b> (results in the layout of an Mplus .out file;
File &rarr; Save output) and, for an EFA, <b>Plots</b> (scree plot with parallel analysis).</p>
<p>Two more tabs can be switched on in the <b>View</b> menu (Latentio remembers the choice):</p>
<ul>
<li><b>Input</b> &ndash; the input exactly as it was run</li>
<li><b>lavaan R Script</b> &ndash; a complete R script (data, MISSING, DEFINE, model, the same estimator
and options) that reproduces the analysis in R or RStudio; buttons <b>Copy</b> and <b>Save as .R</b>.
Useful for reviewers and supervisors; you do not need R to use Latentio.</li>
</ul>
<p>Examples: File &rarr; Examples &rarr; ex1_cfa &hellip; ex5_mediation, ex6_moderated_mediation, ex7_efa.</p>
<p>Coming next: multiple-group analysis and measurement invariance, latent profile analysis.</p>
"""


class Worker(QObject):
    finished = Signal(str, str)  # output text ("" when cancelled), status message
    progress = Signal(int, int)  # bootstrap draws done, total

    def __init__(self, text, input_dir, rscript, input_name=""):
        super().__init__()
        self.text, self.input_dir, self.rscript = text, input_dir, rscript
        self.input_name = input_name
        self.r_script = None  # generated lavaan R script (None if the input could not be read)
        self.job = None
        self.result = None
        self.lavaan_version = None
        self.r_version = None
        self.cancel_event = threading.Event()

    def run(self):
        log = get_logger()
        log.info("worker started")
        try:
            job = parse_input(self.text)
            result = run_job(job, self.input_dir, self.rscript,
                             progress=lambda d, t: self.progress.emit(d, t), cancel=self.cancel_event)
            self.job, self.result = job, result
            self.lavaan_version = result.get("lavaan_version")
            self.r_version = result.get("r_version")
            out = format_output(job, result)
            try:
                self.r_script = generate_r_script(job, self.input_dir, self.input_name, self.lavaan_version)
            except Exception:
                log.exception("R script could not be generated")
            if result.get("error"):
                status = "Estimation error - see output"
            elif not result.get("converged"):
                status = "Model did not converge - see output"
            else:
                status = f"Finished in {result.get('elapsed', 0):.1f} s"
            self.finished.emit(out, status)
        except Cancelled:
            self.finished.emit("", "Analysis cancelled")
        except (MplusSyntaxError, DataError, EngineError) as e:
            self.finished.emit(format_error(self.text, e), "Error in input - see output")
        except Exception as e:  # unexpected: show details
            log.exception("unexpected error in worker")
            self.finished.emit(format_error(self.text, RuntimeError(
                f"Unexpected error: {e}\n\n{traceback.format_exc()}")), "Unexpected error")
        log.info("worker finished")


class CitationDialog(QDialog):
    """Citation texts, each copied to the clipboard with one click."""

    def __init__(self, parent, lavaan_version=None, r_version=None, efa=False, psych_version=None,
                 psych_year=None):
        super().__init__(parent)
        self.setWindowTitle(f"How to cite {APP_NAME}")
        self.resize(780, 680)
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)
        intro = QLabel(f"When you publish results obtained with {APP_NAME}, please cite {APP_NAME} and "
                       "lavaan, the R package that performs the estimation. Click <b>Copy</b> to put a "
                       "citation on the clipboard, then paste it into Word or your reference manager.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        if not lavaan_version:
            note = QLabel("<span style='color:#5f6368'>Run a model once and the methods sentence will also "
                          "include the exact lavaan and R versions.</span>")
            note.setWordWrap(True)
            lay.addWidget(note)
        if efa:
            note = QLabel("<span style='color:#188038'>Your last analysis was an EFA: KMO and Bartlett's test "
                          "were computed with the R package <b>psych</b>, so its citation is added below.</span>")
            note.setWordWrap(True)
            lay.addWidget(note)
        apa_t, apa_h, bib = citation.apa_text(), citation.apa_html(), citation.bibtex()
        if efa:
            apa_t += "\n\n" + citation.psych_apa(psych_version, psych_year)
            apa_h += "<p>" + citation.psych_apa_html(psych_version, psych_year) + "</p>"
            bib += "\n" + citation.psych_bibtex(psych_version, psych_year)
        self._blocks = [
            ("APA 7th edition", apa_t, apa_h),
            ("BibTeX (LaTeX, Zotero, Mendeley)", bib, None),
            ("Sentence for the Methods section",
             citation.methods_sentence(lavaan_version, r_version, psych_version, psych_year, efa), None),
        ]
        if efa:
            self._blocks.append(("References for the EFA methods (optional, APA)", citation.efa_methods_text(),
                                 citation.efa_methods_html()))
        for title, text, html_text in self._blocks:
            box = QGroupBox(title)
            bl = QVBoxLayout(box)
            view = QPlainTextEdit(text)
            view.setReadOnly(True)
            view.setFont(mono_font(9) if title.startswith("BibTeX") else view.font())
            lines = sum(len(part) // 95 + 1 for part in text.split("\n"))   # wrapped lines
            view.setFixedHeight(min(220, 18 * max(lines, 3 if "Methods" in title else 5) + 12))
            row = QHBoxLayout()
            row.addStretch(1)
            btn = QPushButton("Copy")
            btn.setIcon(self.style().standardIcon(QStyle.SP_DialogApplyButton))
            btn.clicked.connect(lambda checked=False, t=text, h=html_text, b=btn: self._copy(t, h, b))
            row.addWidget(btn)
            bl.addWidget(view)
            bl.addLayout(row)
            lay.addWidget(box)
        bottom = QHBoxLayout()
        all_btn = QPushButton("Copy all")
        all_btn.clicked.connect(lambda: self._copy("\n\n".join(t for _, t, _ in self._blocks), None, all_btn))
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        bottom.addWidget(QLabel(f"{APP_NAME} {__version__} · {AUTHOR} · "
                                f"<a href='mailto:{AUTHOR_EMAIL}'>{AUTHOR_EMAIL}</a>"))
        bottom.itemAt(0).widget().setOpenExternalLinks(True)
        bottom.addStretch(1)
        bottom.addWidget(all_btn)
        bottom.addWidget(close)
        outer.addLayout(bottom)

    def _copy(self, text, html_text, button):
        mime = QMimeData()
        mime.setText(text)
        if html_text:
            mime.setHtml(html_text)  # keeps italics when pasted into Word
        QGuiApplication.clipboard().setMimeData(mime)
        old = button.text()
        button.setText("Copied ✓")
        button.setEnabled(False)
        QTimer.singleShot(1500, lambda: (button.setText(old), button.setEnabled(True)))


class MainWindow(QMainWindow):
    def __init__(self, settings: QSettings | None = None):
        super().__init__()
        self.settings = settings or QSettings("Latentio", "Latentio")
        self.path: str | None = None
        self.thread: QThread | None = None
        self.worker = None
        self._fit_to_screen()
        icon_path = resource_path("resources", "opensem.png")
        if os.path.isfile(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self._build_ui()
        self._build_actions()
        self.new_file(ask=False)

    # ---------------------------------------------------------------- UI
    def _fit_to_screen(self):
        """Open at a size that fits the screen (laptops, 125-150 % Windows scaling)."""
        saved = self.settings.value("geometry")
        if saved is not None and self.restoreGeometry(saved):
            scr = QGuiApplication.screenAt(self.frameGeometry().center())
            if scr is not None and scr.availableGeometry().contains(self.frameGeometry()):
                return
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            self.resize(1400, 850)
            return
        avail = scr.availableGeometry()
        w = min(1500, int(avail.width() * 0.92))
        h = min(880, int(avail.height() * 0.88))
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w) // 2, avail.y() + max(0, (avail.height() - h) // 3))
        if avail.width() < 1300 or avail.height() < 760:
            self.setWindowState(Qt.WindowMaximized)

    def _build_ui(self):
        split = QSplitter(Qt.Horizontal)
        split.setHandleWidth(6)

        # left: data / variables
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(8, 8, 4, 8)
        title = QLabel("<b>Data</b>")
        self.data_label = QLabel("No data loaded")
        self.data_label.setWordWrap(True)
        self.data_label.setStyleSheet("color:#5f6368;")
        btns = QHBoxLayout()
        b_open = QPushButton("Open data…")
        b_open.clicked.connect(self.open_data)
        b_ins = QPushButton("Insert variables")
        b_ins.setToolTip("Insert the selected variables at the cursor (or double-click a variable)")
        b_ins.clicked.connect(self.insert_selected_vars)
        btns.addWidget(b_open)
        btns.addWidget(b_ins)
        self.var_table = QTableWidget(0, 4)
        self.var_table.setHorizontalHeaderLabels(["Variable", "Type", "N", "Missing"])
        self.var_table.verticalHeader().setVisible(False)
        self.var_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.var_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.var_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            self.var_table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.var_table.cellDoubleClicked.connect(lambda r, c: self.insert_vars([self.var_table.item(r, 0).text()]))
        lv.addWidget(title)
        lv.addWidget(self.data_label)
        lv.addLayout(btns)
        lv.addWidget(self.var_table, 1)

        # middle: input editor
        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(4, 8, 4, 8)
        head = QHBoxLayout()
        self.input_label = QLabel("<b>Input</b>")
        run_btn = QPushButton("  Run  ")
        run_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        run_btn.setStyleSheet("QPushButton{background:#0B57D0;color:white;font-weight:bold;padding:5px 14px;"
                              "border-radius:4px;} QPushButton:disabled{background:#9AA0A6;}")
        run_btn.clicked.connect(self.run)
        self.run_btn = run_btn
        head.addWidget(self.input_label)
        head.addStretch(1)
        self.run_status = QLabel("")
        self.run_status.setStyleSheet("color:#0B57D0; font-weight:bold;")
        head.addWidget(self.run_status)
        head.addWidget(run_btn)
        self.editor = CodeEditor()
        self.editor.document().modificationChanged.connect(lambda _: self._update_title())
        mv.addLayout(head)
        mv.addWidget(self.editor, 1)

        # right: results tabs
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(4, 8, 8, 8)
        rv.addWidget(QLabel("<b>Results</b>"))
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        welcome = QTextBrowser()
        welcome.setOpenExternalLinks(True)
        welcome.setHtml(f"<h2>Welcome to {APP_NAME}</h2>"
                        "<p>Free structural equation modeling with Mplus-style syntax.</p>"
                        "<ol><li>Open a data file (Excel, SPSS, CSV or .dat).</li>"
                        "<li>Write the model in the Input panel.</li>"
                        "<li>Press <b>Run</b> (F5). The output opens here as a new tab.</li></ol>"
                        "<p>See <b>Help → Syntax reference</b> or <b>File → Examples</b> to get started. "
                        "<b>Help → How to cite</b> copies the citation for your paper.</p>"
                        f"<p style='color:#5f6368'>{APP_NAME} {__version__} · {AUTHOR} · {AUTHOR_EMAIL}</p>")
        self.tabs.addTab(welcome, "Start")
        rv.addWidget(self.tabs, 1)

        split.addWidget(left)
        split.addWidget(mid)
        split.addWidget(right)
        split.setSizes([260, 520, 720])
        split.setStretchFactor(1, 1)
        split.setStretchFactor(2, 2)
        self.setCentralWidget(split)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMinimumWidth(260)
        self.progress.setMaximumWidth(320)
        self.progress.setFormat("Bootstrap %v / %m")
        self.progress.hide()
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setToolTip("Stop the running analysis")
        self.cancel_btn.clicked.connect(self.cancel_run)
        self.cancel_btn.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().addPermanentWidget(self.cancel_btn)
        self._run_timer = QTimer(self)
        self._run_timer.timeout.connect(self._tick)
        self.statusBar().showMessage("Ready")

    def _build_actions(self):
        st = self.style()
        def act(text, slot, shortcut=None, icon=None):
            a = QAction(text, self)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            if icon is not None:
                a.setIcon(st.standardIcon(icon))
            a.triggered.connect(slot)
            return a

        self.a_new = act("&New", lambda: self.new_file(), QKeySequence.New, QStyle.SP_FileIcon)
        self.a_open = act("&Open input…", self.open_input, QKeySequence.Open, QStyle.SP_DialogOpenButton)
        self.a_save = act("&Save", self.save, QKeySequence.Save, QStyle.SP_DialogSaveButton)
        self.a_save_as = act("Save &as…", self.save_as, QKeySequence.SaveAs)
        self.a_data = act("Open &data…", self.open_data, "Ctrl+D", QStyle.SP_DirOpenIcon)
        self.a_run = act("&Run", self.run, "F5", QStyle.SP_MediaPlay)
        self.a_save_out = act("Save &output as…", self.save_output, "Ctrl+Shift+O")
        self.a_rpath = act("Set R location…", self.set_r_path)
        a_exit = act("E&xit", self.close, QKeySequence.Quit)

        m = self.menuBar().addMenu("&File")
        for a in (self.a_new, self.a_open, self.a_save, self.a_save_as):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_data)
        m.addAction(self.a_save_out)
        m.addSeparator()
        ex = m.addMenu("Examples")
        for f in sorted(glob.glob(os.path.join(self._examples_dir(), "*.inp"))):
            name = os.path.splitext(os.path.basename(f))[0]
            ex.addAction(act(name, lambda checked=False, p=f: self.open_input(p)))
        m.addSeparator()
        m.addAction(a_exit)
        v = self.menuBar().addMenu("&View")
        self.a_show_input = QAction("Show &Input tab", self, checkable=True)
        self.a_show_input.setToolTip("Show the input exactly as it was run, next to each result")
        self.a_show_rscript = QAction("Show &lavaan R Script tab", self, checkable=True)
        self.a_show_rscript.setToolTip("Show an R script that reproduces each analysis in R or RStudio")
        for a, key in ((self.a_show_input, "show_input_tab"), (self.a_show_rscript, "show_rscript_tab")):
            a.setChecked(self.settings.value(key, False, type=bool))
            a.toggled.connect(lambda on, k=key: self._set_result_tabs(k, on))
            v.addAction(a)
        r = self.menuBar().addMenu("&Run")
        r.addAction(self.a_run)
        t = self.menuBar().addMenu("&Tools")
        t.addAction(self.a_rpath)
        h = self.menuBar().addMenu("&Help")
        h.addAction(act("Syntax reference", self.show_help, "F1"))
        h.addAction(act(f"How to cite {APP_NAME}…", self.show_citation))
        h.addAction(act("Open log folder", lambda: __import__("webbrowser").open(log_dir())))
        h.addSeparator()
        h.addAction(act(f"About {APP_NAME}", self.about))

        tb = self.addToolBar("Main")
        tb.setMovable(False)
        for a in (self.a_new, self.a_open, self.a_save, None, self.a_data, None, self.a_run):
            if a is None:
                tb.addSeparator()
            else:
                tb.addAction(a)

    # ------------------------------------------------------------ helpers
    def _examples_dir(self):
        """Examples live in Documents/Latentio/examples so that outputs can be written next to them."""
        if getattr(self, "_examples_dir_cache", None) is None:
            self._examples_dir_cache = self._prepare_examples_dir()
        return self._examples_dir_cache

    def _prepare_examples_dir(self):
        cands = [os.path.join(os.path.dirname(sys.executable), "examples"),
                 os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "examples")]
        mei = getattr(sys, "_MEIPASS", None)
        if mei:
            cands.insert(0, os.path.join(mei, "examples"))
        bundled = next((c for c in cands if os.path.isdir(c)), None)
        if bundled is None:
            return cands[-1]
        if not getattr(sys, "frozen", False):
            return bundled
        user_dir = os.path.join(os.path.expanduser("~"), "Documents", "Latentio", "examples")
        try:
            os.makedirs(user_dir, exist_ok=True)
            import filecmp
            for f in os.listdir(bundled):
                src, dst = os.path.join(bundled, f), os.path.join(user_dir, f)
                # examples are read-only: an old or changed copy is replaced by the original
                if not os.path.isfile(src):
                    continue
                if not os.path.exists(dst) or not filecmp.cmp(src, dst, shallow=False):
                    shutil.copy2(src, dst)
            return user_dir
        except OSError:
            return bundled

    def _input_dir(self):
        """Folder used for relative data paths and file dialogs (never the program's own folder)."""
        if self.path and not self._is_internal(self.path):
            return os.path.dirname(self.path)
        if self.path:  # an example opened from inside the program folder
            return os.path.dirname(self.path)
        d = self.settings.value("last_dir", "")
        if d and os.path.isdir(d) and not self._is_internal(d):
            return d
        docs = os.path.join(os.path.expanduser("~"), "Documents")
        return docs if os.path.isdir(docs) else os.path.expanduser("~")

    @staticmethod
    def _is_internal(path):
        app = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else None
        p = os.path.normcase(os.path.abspath(path))
        return bool(app) and p.startswith(os.path.normcase(os.path.abspath(app)))

    def _remember_dir(self, path):
        d = os.path.dirname(path)
        if not self._is_internal(d):
            self.settings.setValue("last_dir", d)

    def _is_example(self, path=None) -> bool:
        """An example from File > Examples (read-only: Run and Save never overwrite it)."""
        path = path or self.path
        if not path:
            return False
        ex = self._examples_dir()
        return (os.path.normcase(os.path.abspath(os.path.dirname(path))) == os.path.normcase(os.path.abspath(ex))
                and os.path.basename(path).lower().startswith("ex") and path.lower().endswith(".inp"))

    def _update_title(self):
        name = os.path.basename(self.path) if self.path else "untitled.inp"
        if self._is_example():
            name += " (example, read-only)"
        mod = "*" if self.editor.document().isModified() else ""
        self.setWindowTitle(f"{name}{mod} - {APP_NAME} {__version__}")
        self.input_label.setText(f"<b>Input</b> &nbsp;<span style='color:#5f6368'>{name}{mod}</span>")

    def _maybe_save(self) -> bool:
        if not self.editor.document().isModified():
            return True
        r = QMessageBox.question(self, APP_NAME, "Save changes to the input?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.save()
        return r == QMessageBox.Discard

    def insert_text(self, text):
        self.editor.insertPlainText(text)
        self.editor.setFocus()

    def _section_at_cursor(self) -> str:
        from ..mplus_parser import SECTION_RE
        before = self.editor.toPlainText()[:self.editor.textCursor().position()]
        last = None
        for m in SECTION_RE.finditer(before):
            last = m
        return re.sub(r"\s+", " ", last.group(1).upper()) if last else ""

    def insert_vars(self, names):
        """Insert variable names at the cursor when it is in VARIABLE, DEFINE or MODEL; otherwise ask."""
        if not names:
            return
        sec = self._section_at_cursor()
        if sec in ("VARIABLE", "DEFINE") or sec.startswith("MODEL"):
            self.insert_text(" ".join(names) + " ")
            return
        where = f"in the {sec} command" if sec else "outside any command"
        box = QMessageBox(self)
        box.setWindowTitle("Insert variables")
        box.setText(f"The cursor is {where}, where variable names do not belong.\n\n"
                    f"Add {', '.join(names)} to USEVARIABLES instead?")
        b_use = box.addButton("Add to USEVARIABLES", QMessageBox.AcceptRole)
        b_here = box.addButton("Insert at the cursor", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is b_use:
            self._add_to_usevariables(names)
        elif box.clickedButton() is b_here:
            self.insert_text(" ".join(names) + " ")

    def _add_to_usevariables(self, names):
        from ..mplus_parser import SECTION_RE
        text = self.editor.toPlainText()
        secs = list(SECTION_RE.finditer(text))
        var = next((i for i, m in enumerate(secs) if m.group(1).strip().upper() == "VARIABLE"), None)
        if var is None:
            data = next((i for i, m in enumerate(secs) if m.group(1).strip().upper() == "DATA"), None)
            pos = secs[data + 1].start() if data is not None and data + 1 < len(secs) else len(text)
            new = text[:pos] + ("" if text[:pos].endswith("\n") or pos == 0 else "\n") + \
                "VARIABLE:\n        USEVARIABLES = " + " ".join(names) + ";\n" + text[pos:]
        else:
            start = secs[var].end()
            end = secs[var + 1].start() if var + 1 < len(secs) else len(text)
            body = text[start:end]
            m = re.search(r"\bUSEV\w*\s*(?:=|\s+ARE\s+)([^;]*);", body, re.I)
            if m:
                from ..mplus_parser import expand_list, tokenize_list
                try:
                    present = {t.upper() for t in expand_list(tokenize_list(m.group(1)))}
                except MplusSyntaxError:
                    present = {t.upper() for t in m.group(1).split()}
                add = [n for n in names if n.upper() not in present]
                if not add:
                    self.statusBar().showMessage("These variables are already in USEVARIABLES.", 5000)
                    return
                at = start + m.end(1)
                new = text[:at].rstrip() + " " + " ".join(add) + text[at:]
            else:
                line_end = text.find("\n", secs[var].start())
                at = len(text) if line_end < 0 else line_end + 1
                new = text[:at] + "        USEVARIABLES = " + " ".join(names) + ";\n" + text[at:]
        cur = self.editor.textCursor()
        cur.beginEditBlock()
        cur.select(cur.SelectionType.Document)
        cur.insertText(new)
        cur.endEditBlock()
        self.statusBar().showMessage("Added to USEVARIABLES: " + " ".join(names), 5000)

    def insert_selected_vars(self):
        rows = sorted({i.row() for i in self.var_table.selectedItems()})
        if rows:
            self.insert_vars([self.var_table.item(r, 0).text() for r in rows])

    # ------------------------------------------------------------- files
    def new_file(self, ask=True):
        if ask and not self._maybe_save():
            return
        self.path = None
        self.var_table.setRowCount(0)
        self.data_label.setText("No data loaded")
        self.editor.setPlainText(NEW_TEMPLATE)
        self.editor.document().setModified(False)
        self._update_title()

    def open_input(self, path=None):
        if not self._maybe_save():
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Open input", self._input_dir(),
                                                  "Input files (*.inp);;All files (*)")
            if not path:
                return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Cannot open the file:\n{e}")
            return
        self.path = path
        self._remember_dir(path)
        self.editor.setPlainText(text)
        self.editor.document().setModified(False)
        self._update_title()
        self._load_vars_from_input(text)
        if self._is_example(path):
            self.statusBar().showMessage("Example opened read-only: you can change and run it; "
                                         "File > Save as… keeps your version.", 10000)

    def save(self) -> bool:
        if not self.path or self._is_example():
            return self.save_as()
        try:
            with open(self.path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self.editor.toPlainText())
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Cannot save the file:\n{e}")
            return False
        self.editor.document().setModified(False)
        self._update_title()
        self.statusBar().showMessage(f"Saved {self.path}", 4000)
        return True

    def save_as(self) -> bool:
        start = self._input_dir()
        if self._is_example():
            base = os.path.splitext(os.path.basename(self.path))[0]
            start = os.path.join(os.path.dirname(self._examples_dir()), base + "_my.inp")
        path, _ = QFileDialog.getSaveFileName(self, "Save input", start, "Input files (*.inp);;All files (*)")
        if not path:
            return False
        if not os.path.splitext(path)[1]:
            path += ".inp"
        if self._is_example(path) and os.path.exists(path):
            QMessageBox.information(self, APP_NAME, "The examples are read-only. Please choose another name or folder.")
            return False
        old_dir = self._input_dir()
        self.path = path
        self._remember_dir(path)
        self._rebase_data_path(old_dir, os.path.dirname(path))
        return self.save()

    def _rebase_data_path(self, old_dir, new_dir):
        """Keep DATA: FILE pointing at the same file after the input moves."""
        text = self.editor.toPlainText()
        m = re.search(r"(FILE\s*(?:=|\s+IS\s+)\s*)(\"[^\"]+\"|'[^']+'|[^;\n]+)", text, re.I)
        if not m:
            return
        f = m.group(2).strip().strip('"').strip("'")
        abs_f = f if os.path.isabs(f) else os.path.normpath(os.path.join(old_dir, f))
        if not os.path.isfile(abs_f):
            return
        self._set_data_file(abs_f, new_dir)

    def _set_data_file(self, abs_path, base_dir=None):
        base_dir = base_dir or self._input_dir()
        try:
            rel = os.path.relpath(abs_path, base_dir)
            use = rel if not rel.startswith("..") else abs_path
        except ValueError:  # different drive on Windows
            use = abs_path
        use = use.replace("\\", "/")
        if " " in use or ";" in use:
            use = f'"{use}"'
        text = self.editor.toPlainText()
        rx = re.compile(r"(FILE\s*(?:=|\s+IS\s+)\s*)(\"[^\"]+\"|'[^']+'|[^;\n]+)", re.I)
        if rx.search(text):
            text = rx.sub(lambda m: m.group(1) + use, text, count=1)
        elif re.search(r"^\s*DATA\s*:", text, re.I | re.M):
            text = re.sub(r"(^\s*DATA\s*:)", lambda m: f"{m.group(1)} FILE = {use};", text, count=1, flags=re.I | re.M)
        else:
            text = f"DATA:     FILE = {use};\n\n" + text
        cur = self.editor.textCursor()
        cur.select(cur.SelectionType.Document)
        cur.insertText(text)  # keeps undo history

    def open_data(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open data", self._input_dir(), FILE_FILTER)
        if not path:
            return
        names = extract_data_info(self.editor.toPlainText())[1] or None
        try:
            df = read_data(path, names)
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Cannot read the data file:\n{e}")
            return
        self._remember_dir(path)
        self._show_vars(path, df)
        self._set_data_file(path)
        self._show_data_tab(df, os.path.basename(path))

    def _load_vars_from_input(self, text):
        f, names = extract_data_info(text)
        if not f:
            return
        path = f if os.path.isabs(f) else os.path.join(self._input_dir(), f)
        if not os.path.isfile(path):
            self.data_label.setText(f"Data file not found:<br>{f}")
            self.var_table.setRowCount(0)
            return
        try:
            df = read_data(path, names or None)
        except Exception as e:
            self.data_label.setText(f"Cannot read {os.path.basename(path)}:<br>{e}")
            self.var_table.setRowCount(0)
            return
        self._show_vars(path, df)

    def _show_vars(self, path, df):
        info = describe(df)
        self.data_label.setText(f"{os.path.basename(path)}<br>{len(df)} cases, {len(info)} variables")
        self.data_label.setToolTip(path)
        self.var_table.setRowCount(len(info))
        for i, v in enumerate(info):
            for j, val in enumerate((v["name"], v["type"], v["n"], v["missing"])):
                it = QTableWidgetItem(str(val))
                if j > 1:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if v["type"] == "text":
                    it.setForeground(Qt.gray)
                self.var_table.setItem(i, j, it)

    def _show_data_tab(self, df, name):
        table = QTableWidget(min(len(df), 1000), len(df.columns))
        table.setHorizontalHeaderLabels(list(df.columns))
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for i in range(table.rowCount()):
            for j, c in enumerate(df.columns):
                v = df.iat[i, j]
                table.setItem(i, j, QTableWidgetItem("" if v != v else str(v)))
        idx = self.tabs.addTab(table, f"Data: {name}")
        self.tabs.setCurrentIndex(idx)

    # ------------------------------------------------------------ running
    def run(self):
        if self.thread is not None:
            return
        text = self.editor.toPlainText()
        if self.path and self.editor.document().isModified() and not self._is_example():
            self.save()
        rscript = self.settings.value("rscript", "") or None
        try:
            find_rscript(rscript)
        except EngineError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        self.run_btn.setEnabled(False)
        self.a_run.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.show()
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.show()
        self.statusBar().showMessage("Running…")
        get_logger().info("Run clicked: %s", self.path or "untitled")
        self._run_started = __import__("time").time()
        self._run_timer.start(1000)
        self.thread = QThread(self)
        self.worker = Worker(text, self._input_dir(), rscript,
                             os.path.basename(self.path) if self.path else "")
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished.connect(self._run_finished)
        self.worker.finished.connect(self.thread.quit)
        self.thread.finished.connect(self._thread_done)
        self.thread.start()

    def _tick(self):
        if self.thread is None:
            self._run_timer.stop()
            return
        secs = int(__import__("time").time() - self._run_started)
        if self.progress.maximum() == 0:
            self.statusBar().showMessage(f"Running… {secs} s")
            self.run_status.setText(f"Running… {secs} s")

    def _on_progress(self, done, total):
        if total > 0:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
            self.run_status.setText(f"Bootstrap {done} / {total}  (Cancel at the bottom)")
            self.progress.setTextVisible(True)
            self.statusBar().showMessage(f"Bootstrap on {default_cores()} processor core(s)…")

    def cancel_run(self):
        if self.thread is not None:
            self.worker.cancel_event.set()
            self.cancel_btn.setEnabled(False)
            self.statusBar().showMessage("Cancelling…")

    def _thread_done(self):
        get_logger().info("thread done")
        if self.thread is not None:
            self.thread.deleteLater()
        if self.worker is not None:
            self.worker.deleteLater()
        self.thread = None
        self.worker = None
        if not self.run_btn.isEnabled():  # finished signal was lost: recover
            self.run_btn.setEnabled(True)
            self.a_run.setEnabled(True)
            self.progress.hide()
            self.cancel_btn.hide()

    def _run_finished(self, output, status):
        # always give the controls back first, whatever happens below
        self._run_timer.stop()
        self.run_btn.setEnabled(True)
        self.a_run.setEnabled(True)
        self.progress.hide()
        self.cancel_btn.hide()
        self.run_status.setText("")
        self.statusBar().showMessage(status, 10000)
        log = get_logger()
        log.info("run finished: %s (output %d chars)", status, len(output or ""))
        r_script, input_text, job, result = None, "", None, None
        try:
            worker = self.worker
            if worker is not None:
                r_script, input_text = worker.r_script, worker.text
                job, result = worker.job, worker.result
            if worker is not None and worker.lavaan_version:
                self.settings.setValue("lavaan_version", worker.lavaan_version)
                self.settings.setValue("r_version", worker.r_version or "")
            if job is not None and result and not result.get("error"):
                efa = (result.get("efa") or {}) if job.efa else {}
                self.settings.setValue("cite_efa", bool(job.efa))   # the citation follows the last analysis
                if efa.get("psych_version"):
                    self.settings.setValue("psych_version", efa.get("psych_version"))
                    self.settings.setValue("psych_year", efa.get("psych_year") or "")
        except RuntimeError:
            pass
        if not output:  # cancelled
            return
        try:
            name = (os.path.splitext(os.path.basename(self.path))[0] if self.path else "untitled") + ".out"
            if self.path:
                out_path = os.path.splitext(self.path)[0] + ".out"
                try:
                    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
                        fh.write(output)
                except OSError:
                    log.warning("could not write %s", out_path)
            view = ResultView(output, input_text, r_script, name, suggested_file_name(self.path),
                              self._input_dir(), plots=self._plots_for(job, result))
            view.job, view.result = job, result
            view.set_optional_tabs(self.a_show_input.isChecked(), self.a_show_rscript.isChecked())
            if job is not None and job.efa and result and (result.get("efa") or {}).get("solutions"):
                view.add_action("Suggest CFA model…", lambda checked=False, v=view: self.suggest_cfa(v),
                                "Latentio suggests a CFA model from an EFA solution; you review and confirm it. "
                                "Nothing is run automatically.")
            idx = self.tabs.addTab(view, name)
            self.tabs.setCurrentIndex(idx)
            self.tabs.setTabToolTip(idx, status)
        except Exception:
            log.exception("showing the output failed")
            QMessageBox.critical(self, APP_NAME, "The results could not be shown.\n\n" + traceback.format_exc()
                                 + f"\nDetails are in {log_dir()}")

    def _set_result_tabs(self, key, on):
        """View menu: show or hide the Input / lavaan R Script tabs of all results (remembered)."""
        self.settings.setValue(key, bool(on))
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, ResultView):
                w.set_optional_tabs(self.a_show_input.isChecked(), self.a_show_rscript.isChecked())

    def suggest_cfa(self, view):
        from .suggest_cfa import SuggestCfaDialog
        efa_name = view.output_name[:-4] + ".inp" if view.output_name.endswith(".out") else ""
        dlg = SuggestCfaDialog(self, view.job, view.result, view.input_editor.toPlainText(), efa_name)
        if not dlg.solutions:
            QMessageBox.information(self, APP_NAME, "No EFA solution converged, so no CFA model can be suggested.")
            return
        if dlg.exec() != QDialog.Accepted or not dlg.created_text:
            return
        if not self._maybe_save():
            return
        # the new input is untitled; relative data paths are read from the folder of the EFA input
        if os.path.isdir(view.default_dir) and not self._is_internal(view.default_dir):
            self.settings.setValue("last_dir", view.default_dir)
        self.path = None
        self.editor.setPlainText(dlg.created_text)
        self.editor.document().setModified(True)
        self._update_title()
        self._load_vars_from_input(dlg.created_text)
        self.statusBar().showMessage("New CFA input created from the EFA. Review it, save it, then press Run.", 15000)
        get_logger().info("CFA input created from EFA (%s)", efa_name)

    def _plots_for(self, job, result):
        """Plots for the Plots tab (EFA: scree plot with parallel analysis)."""
        if not job or not job.efa or not result or not (result.get("efa") or {}).get("eigen"):
            return []
        from .plots import PlotPanel, ScreePlot
        efa = result["efa"]
        pa = efa.get("parallel") or {}
        eig = efa["eigen"] if isinstance(efa["eigen"], list) else [efa["eigen"]]
        plot = ScreePlot(eig, pa.get("mean"), pa.get("p95"), pa.get("suggested"))
        base = os.path.splitext(os.path.basename(self.path))[0] if self.path else "efa"
        note = ("Blue: eigenvalues of the sample correlation matrix. Grey: eigenvalues of random data of the same "
                "size (parallel analysis). Factors whose blue point lies above the dashed line are kept.")
        return [("Plots", PlotPanel(plot, base + "_scree.png", self._input_dir(), note))]

    def _close_tab(self, idx):
        w = self.tabs.widget(idx)
        self.tabs.removeTab(idx)
        w.deleteLater()

    def save_output(self):
        w = self.tabs.currentWidget()
        if isinstance(w, ResultView):
            w = w.output_editor
        if not isinstance(w, CodeEditor):
            QMessageBox.information(self, APP_NAME, "Select an output tab first.")
            return
        default = os.path.join(self._input_dir(), w.property("output_name") or "output.out")
        path, _ = QFileDialog.getSaveFileName(self, "Save output", default, "Output files (*.out);;Text (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(w.toPlainText())

    # ------------------------------------------------------------ dialogs
    def set_r_path(self):
        cur = self.settings.value("rscript", "")
        path, _ = QFileDialog.getOpenFileName(self, "Select Rscript program", cur or "",
                                              "Rscript (Rscript.exe Rscript);;All files (*)")
        if path:
            self.settings.setValue("rscript", path)
            self.statusBar().showMessage(f"R location set: {path}", 5000)

    def show_help(self):
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == "Syntax reference":
                self.tabs.setCurrentIndex(i)
                return
        b = QTextBrowser()
        b.setHtml(SYNTAX_HELP)
        self.tabs.setCurrentIndex(self.tabs.addTab(b, "Syntax reference"))

    def show_citation(self):
        CitationDialog(self, self.settings.value("lavaan_version", "") or None,
                       self.settings.value("r_version", "") or None,
                       efa=self.settings.value("cite_efa", False, type=bool),
                       psych_version=self.settings.value("psych_version", "") or None,
                       psych_year=self.settings.value("psych_year", "") or None).exec()

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle(f"About {APP_NAME}")
        box.setTextFormat(Qt.RichText)
        box.setText(f"<h3>{APP_NAME} {__version__}</h3>"
                    "<p>Free structural equation modeling with Mplus-style syntax.</p>"
                    "<p><b>Free and open</b> &ndash; free software for every researcher, now and in the future.<br>"
                    "<b>Reproducible</b> &ndash; every analysis can be re-run; a complete R (lavaan) script "
                    "reproduces the results without Latentio (View &rarr; Show lavaan R Script tab).<br>"
                    "<b>Transparent</b> &ndash; open source code, documented architecture, and results "
                    f"checked against published values, lavaan and Mplus (<a href='{PROJECT_URL}/blob/main/"
                    "VALIDATION.md'>validation</a>).</p>"
                    f"<p><b>Author:</b> {AUTHOR}<br>"
                    f"<a href='mailto:{AUTHOR_EMAIL}'>{AUTHOR_EMAIL}</a><br>"
                    f"<a href='{PROJECT_URL}'>{PROJECT_URL}</a></p>"
                    "<p>Estimation is done by the R package <b>lavaan</b> "
                    "(Rosseel, 2012, <i>Journal of Statistical Software</i>, 48(2), 1–36).</p>"
                    f"<p>Copyright © {RELEASE_YEAR} {AUTHOR}. This program is free software under the "
                    "GNU General Public License v3. It is not affiliated with Mplus or Muthén &amp; Muthén.</p>")
        cite = box.addButton("How to cite…", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is cite:
            self.show_citation()

    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        if self.thread is not None:
            self.worker.cancel_event.set()
        if self._maybe_save():
            event.accept()
        else:
            event.ignore()


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Latentio.Latentio")
        except Exception:
            pass
    log = get_logger()

    def excepthook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb))
        log.error("uncaught exception:\n%s", text)
        try:
            QMessageBox.critical(None, APP_NAME, f"An unexpected error occurred:\n\n{text[-1500:]}\n"
                                 f"Details are in {log_dir()}")
        except Exception:
            pass
    sys.excepthook = excepthook
    threading.excepthook = lambda a: excepthook(a.exc_type, a.exc_value, a.exc_traceback)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    w = MainWindow()
    w.show()
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith(".inp") and os.path.isfile(sys.argv[1]):
        w.open_input(sys.argv[1])
    sys.exit(app.exec())
