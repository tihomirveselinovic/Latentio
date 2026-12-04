"""Result view for one run: Output | Input | lavaan R Script.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import os
import re

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from ..rscript import HEADER_STATUS, HEADER_SUBTITLE, HEADER_TITLE
from .editor import CodeEditor, mono_font


def _fmt(color, bold=False, italic=False):
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(QFont.Bold)
    f.setFontItalic(italic)
    return f


class RHighlighter(QSyntaxHighlighter):
    """Small highlighter for the generated R script."""

    def __init__(self, document):
        super().__init__(document)
        self.rules = [
            (re.compile(r"\b\d+(\.\d+)?L?\b"), _fmt("#098658")),
            (re.compile(r"\b(library|if|else|for|in|function|TRUE|FALSE|NA|NULL)\b"), _fmt("#0B57D0", bold=True)),
            (re.compile(r"\b(sem|cfa|summary|parameterEstimates|standardizedSolution|modindices|lavInspect|"
                        r"read\.table|read_excel|read_sav)\b"), _fmt("#795E26", bold=True)),
            (re.compile(r"(<-|=~|~~|~|:=)"), _fmt("#C2185B", bold=True)),
            (re.compile(r'"[^"\n]*"'), _fmt("#A31515")),
        ]
        self.comment = _fmt("#2E7D32", italic=True)

    def highlightBlock(self, text):
        in_str = False
        cut = len(text)
        for i, ch in enumerate(text):
            if ch == '"':
                in_str = not in_str
            elif ch == "#" and not in_str:
                cut = i
                break
        code = text[:cut]
        for rx, fmt in self.rules:
            for m in rx.finditer(code):
                self.setFormat(m.start(), m.end() - m.start(), fmt)
        if cut < len(text):
            self.setFormat(cut, len(text) - cut, self.comment)


class ResultView(QWidget):
    """Tabs for one run. `output_editor` is the Output text (used by Save output)."""

    def __init__(self, output: str, input_text: str, r_script: str | None, output_name: str,
                 r_file_name: str, default_dir: str, plots=None, parent=None):
        super().__init__(parent)
        self.output_name = output_name
        self.r_file_name = r_file_name
        self.default_dir = default_dir
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.sub = QTabWidget()
        self.sub.setDocumentMode(True)
        self.actions_row = QHBoxLayout()
        self.actions_row.setContentsMargins(6, 4, 6, 0)
        self.actions_row.addStretch(1)
        lay.addLayout(self.actions_row)
        lay.addWidget(self.sub)

        self.output_editor = CodeEditor(read_only=True, highlight=False)
        self.output_editor.setFont(mono_font(9))
        self.output_editor.setPlainText(output)
        self.output_editor.setProperty("output_name", output_name)
        self.sub.addTab(self.output_editor, "Output")

        self.input_editor = CodeEditor(read_only=True)
        self.input_editor.setFont(mono_font(9))
        self.input_editor.setPlainText(input_text)
        self.input_editor.setToolTip("The input exactly as it was run")
        self.sub.addTab(self.input_editor, "Input")

        self.r_script = r_script
        self.r_tab = self._build_r_tab(r_script)
        self.sub.addTab(self.r_tab, "lavaan R Script")
        for title, widget in plots or []:
            self.sub.addTab(widget, title)

    def set_optional_tabs(self, show_input: bool, show_rscript: bool):
        """Input and lavaan R Script are hidden unless switched on in the View menu."""
        self.sub.setTabVisible(self.sub.indexOf(self.input_editor), bool(show_input))
        self.sub.setTabVisible(self.sub.indexOf(self.r_tab), bool(show_rscript))
        if not self.sub.isTabVisible(self.sub.currentIndex()):
            self.sub.setCurrentIndex(0)
        visible = sum(self.sub.isTabVisible(i) for i in range(self.sub.count()))
        self.sub.tabBar().setVisible(visible > 1)   # only the Output: no tab bar, a simple view

    def add_action(self, text, slot, tooltip=""):
        """A button above the result tabs (e.g. 'Suggest CFA model...' for an EFA)."""
        b = QPushButton(text)
        b.setToolTip(tooltip)
        b.setStyleSheet("QPushButton{font-weight:bold; padding:4px 12px;}")
        b.clicked.connect(slot)
        self.actions_row.insertWidget(0, b)
        return b

    # ----------------------------------------------------------------- R tab
    def _build_r_tab(self, script):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 6, 6, 6)
        head = QHBoxLayout()
        title = QLabel(f"<span style='font-size:12pt; font-weight:bold'>{HEADER_TITLE}</span>")
        self.r_status = QLabel()
        if script:
            self.r_status.setText(f"<span style='color:#188038; font-weight:bold'>&#10003; {HEADER_STATUS}</span>")
        else:
            self.r_status.setText("<span style='color:#B3261E; font-weight:bold'>Not available</span>")
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.r_status)
        v.addLayout(head)
        sub = QLabel(HEADER_SUBTITLE if script else
                     "The R script is created when the input can be read without errors.")
        sub.setStyleSheet("color:#5f6368;")
        v.addWidget(sub)
        self.r_editor = CodeEditor(read_only=True, highlight=False)
        self.r_editor.setFont(mono_font(9))
        self.r_editor.setPlainText(script or "")
        self._r_hl = RHighlighter(self.r_editor.document())
        v.addWidget(self.r_editor, 1)
        btns = QHBoxLayout()
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setToolTip("Copy the whole R script to the clipboard")
        self.copy_btn.clicked.connect(self.copy_r)
        self.save_r_btn = QPushButton("Save as .R…")
        self.save_r_btn.clicked.connect(self.save_r)
        for b in (self.copy_btn, self.save_r_btn):
            b.setEnabled(bool(script))
            btns.addWidget(b)
        btns.addStretch(1)
        v.addLayout(btns)
        return w

    def copy_r(self):
        if not self.r_script:
            return
        QGuiApplication.clipboard().setText(self.r_script)
        self.copy_btn.setText("Copied ✓")
        QTimer.singleShot(1500, lambda: self.copy_btn.setText("Copy"))

    def save_r(self):
        if not self.r_script:
            return
        default = os.path.join(self.default_dir, self.r_file_name)
        path, _ = QFileDialog.getSaveFileName(self, "Save R script", default, "R scripts (*.R);;All files (*)")
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += ".R"
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(self.r_script)
        except OSError as e:
            QMessageBox.warning(self, "Save R script", f"The file could not be saved:\n{e}")
