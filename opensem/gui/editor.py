"""Syntax editor with line numbers and Mplus syntax highlighting.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import re

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QPainter, QSyntaxHighlighter,
                           QTextCharFormat, QTextFormat)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget


def mono_font(size: int = 10) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    for fam in ("Consolas", "Cascadia Mono", "Courier New"):
        if fam in QFontDatabase.families():
            f = QFont(fam)
            break
    f.setPointSize(size)
    f.setStyleHint(QFont.Monospace)
    return f


def _fmt(color: str, bold=False, italic=False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(QFont.Bold)
    f.setFontItalic(italic)
    return f


class MplusHighlighter(QSyntaxHighlighter):
    COMMANDS = r"\b(TITLE|DATA|VARIABLE|DEFINE|ANALYSIS|MODEL(?:\s+\w+)?|OUTPUT|SAVEDATA|PLOT)\s*:"
    KEYWORDS = r"\b(BY|ON|WITH|PON|PWITH|IS|ARE|IND|VIA|NEW)\b"
    OPTIONS = (r"\b(FILE|TYPE|NAMES|USEVARIABLES|USEV|CATEGORICAL|MISSING|GROUPING|IDVARIABLE|"
               r"ESTIMATOR|STANDARDIZED|STAND|MODINDICES|SAMPSTAT|CINTERVAL|LISTWISE|ALL|BOOTSTRAP|BSEED|"
               r"BCBOOTSTRAP|CENTER|GRANDMEAN|STANDARDIZE|MEAN|SUM|LOG|EXP|SQRT|ABS|EFA|ROTATION|GEOMIN|OBLIMIN|"
               r"QUARTIMIN|PROMAX|VARIMAX|CF-VARIMAX|CF-QUARTIMAX|ORTHOGONAL|OBLIQUE|SPLITHALF|CLUSTER|COMPLEX)\b")

    def __init__(self, document):
        super().__init__(document)
        self.rules = [
            (re.compile(r"[-+]?\b\d+(\.\d+)?\b"), _fmt("#098658")),
            (re.compile(r"[@*]"), _fmt("#AF00DB", bold=True)),
            (re.compile(self.OPTIONS, re.I), _fmt("#795E26", bold=True)),
            (re.compile(self.KEYWORDS, re.I), _fmt("#C2185B", bold=True)),
            (re.compile(self.COMMANDS, re.I), _fmt("#0B57D0", bold=True)),
            (re.compile(r"\[|\]|\([^)]*\)"), _fmt("#6A1B9A")),
        ]
        self.comment = _fmt("#2E7D32", italic=True)

    def highlightBlock(self, text: str):
        code = text.split("!", 1)[0]
        title = re.match(r"\s*TITLE\s*:", code, re.I)
        if title:
            self.setFormat(0, title.end(), self.rules[4][1])
            return
        for rx, fmt in self.rules:
            for m in rx.finditer(code):
                self.setFormat(m.start(), m.end() - m.start(), fmt)
        if "!" in text:
            i = text.index("!")
            self.setFormat(i, len(text) - i, self.comment)


class _LineArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_area_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    def __init__(self, parent=None, read_only=False, highlight=True):
        super().__init__(parent)
        self.setFont(mono_font(10))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.setReadOnly(read_only)
        self.line_area = _LineArea(self)
        self.blockCountChanged.connect(self._update_width)
        self.updateRequest.connect(self._update_area)
        self.cursorPositionChanged.connect(self._highlight_line)
        self._update_width()
        self._highlight_line()
        self.highlighter = MplusHighlighter(self.document()) if highlight else None

    def line_area_width(self):
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_width(self, *_):
        self.setViewportMargins(self.line_area_width(), 0, 0, 0)

    def _update_area(self, rect, dy):
        if dy:
            self.line_area.scroll(0, dy)
        else:
            self.line_area.update(0, rect.y(), self.line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_width()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_area.setGeometry(QRect(cr.left(), cr.top(), self.line_area_width(), cr.height()))

    def paint_line_numbers(self, event):
        painter = QPainter(self.line_area)
        painter.fillRect(event.rect(), QColor("#F3F4F6"))
        block = self.firstVisibleBlock()
        num = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        painter.setPen(QColor("#9AA0A6"))
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(0, top, self.line_area.width() - 6, self.fontMetrics().height(),
                                 Qt.AlignRight, str(num + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            num += 1

    def _highlight_line(self):
        if self.isReadOnly():
            self.setExtraSelections([])
            return
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor("#F5F9FF"))
        sel.format.setProperty(QTextFormat.FullWidthSelection, True)
        sel.cursor = self.textCursor()
        sel.cursor.clearSelection()
        self.setExtraSelections([sel])
