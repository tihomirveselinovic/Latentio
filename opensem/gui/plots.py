"""Plots drawn with Qt (no extra libraries): scree plot with parallel analysis.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

BLUE = QColor("#0B57D0")
GREY = QColor("#80868B")
LIGHT = QColor("#BDC1C6")
INK = QColor("#202124")
MUTED = QColor("#5f6368")


def _nice_max(v):
    if v <= 0:
        return 1.0
    exp = 10 ** math.floor(math.log10(v))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * exp >= v:
            return m * exp
    return 10 * exp


class ScreePlot(QWidget):
    """Eigenvalues of the sample correlation matrix with parallel-analysis reference lines."""

    def __init__(self, eigen, random_mean=None, random_p95=None, suggested=None, parent=None):
        super().__init__(parent)
        self.eigen = [float(v) for v in eigen]
        self.mean = [float(v) for v in random_mean] if random_mean else None
        self.p95 = [float(v) for v in random_p95] if random_p95 else None
        self.suggested = suggested
        self.setMinimumSize(420, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(self.backgroundRole(), QColor("white"))
        self.setPalette(pal)

    def paintEvent(self, event):
        p = QPainter(self)
        self.draw(p, self.width(), self.height())
        p.end()

    def draw(self, p: QPainter, w: int, h: int):
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(0, 0, w, h, QColor("white"))
        base = QFont(self.font())
        base.setPointSizeF(9)
        p.setFont(base)
        fm = p.fontMetrics()
        left, right, top, bottom = 56, 24, 44, 70
        plot = QRectF(left, top, max(50, w - left - right), max(50, h - top - bottom))
        n = len(self.eigen)
        ymax = _nice_max(max(self.eigen + (self.p95 or []) + [1.0]) * 1.05)

        def X(i):  # i = 1..n
            return plot.left() + (i - 1) * plot.width() / max(1, n - 1) if n > 1 else plot.center().x()

        def Y(v):
            return plot.bottom() - v / ymax * plot.height()

        # title
        tf = QFont(base)
        tf.setPointSizeF(11)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(INK)
        p.drawText(QRectF(0, 8, w, 22), Qt.AlignHCenter, "Scree plot with parallel analysis")
        p.setFont(base)
        # grid and y axis
        steps = 5
        for k in range(steps + 1):
            v = ymax * k / steps
            y = Y(v)
            p.setPen(QPen(QColor("#E8EAED"), 1))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(MUTED)
            txt = f"{v:g}"
            p.drawText(QRectF(0, y - 8, left - 8, 16), Qt.AlignRight | Qt.AlignVCenter, txt)
        p.setPen(QPen(GREY, 1))
        p.drawLine(QPointF(plot.left(), plot.bottom()), QPointF(plot.right(), plot.bottom()))
        p.drawLine(QPointF(plot.left(), plot.top()), QPointF(plot.left(), plot.bottom()))
        # x labels
        p.setPen(MUTED)
        for i in range(1, n + 1):
            p.drawText(QRectF(X(i) - 15, plot.bottom() + 4, 30, 16), Qt.AlignHCenter, str(i))
        p.drawText(QRectF(plot.left(), plot.bottom() + 20, plot.width(), 16), Qt.AlignHCenter, "Factor number")
        p.save()
        p.translate(14, plot.center().y())
        p.rotate(-90)
        p.drawText(QRectF(-60, -8, 120, 16), Qt.AlignHCenter, "Eigenvalue")
        p.restore()

        def line(vals, pen, dots):
            path = QPainterPath()
            for i, v in enumerate(vals, start=1):
                pt = QPointF(X(i), Y(v))
                path.moveTo(pt) if i == 1 else path.lineTo(pt)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            if dots:
                p.setBrush(pen.color())
                for i, v in enumerate(vals, start=1):
                    p.drawEllipse(QPointF(X(i), Y(v)), 3.5, 3.5)

        if self.mean:
            line(self.mean, QPen(LIGHT, 1.5, Qt.DotLine), False)
        if self.p95:
            line(self.p95, QPen(GREY, 2, Qt.DashLine), False)
        line(self.eigen, QPen(BLUE, 2.2), True)
        # suggested number of factors
        if self.suggested:
            p.setPen(QPen(BLUE, 1, Qt.DotLine))
            x = X(self.suggested)
            p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
        # legend
        items = [("Sample eigenvalues", QPen(BLUE, 2.2))]
        if self.p95:
            items.append(("Random data, 95th percentile", QPen(GREY, 2, Qt.DashLine)))
        if self.mean:
            items.append(("Random data, mean", QPen(LIGHT, 1.5, Qt.DotLine)))
        x0, y0 = plot.left(), h - 26
        for label, pen in items:
            p.setPen(pen)
            p.drawLine(QPointF(x0, y0), QPointF(x0 + 24, y0))
            p.setPen(INK)
            p.drawText(QPointF(x0 + 30, y0 + 4), label)
            x0 += 30 + fm.horizontalAdvance(label) + 22
        if self.suggested is not None:
            p.setPen(MUTED)
            p.drawText(QRectF(plot.left(), top - 20, plot.width(), 16), Qt.AlignRight,
                       f"Parallel analysis suggests {self.suggested} factor(s)")

    def to_image(self, w=1600, h=1000) -> QImage:
        img = QImage(w, h, QImage.Format_ARGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.scale(2, 2)
        self.draw(p, w // 2, h // 2)
        p.end()
        return img


class PlotPanel(QWidget):
    """A plot with a 'Save as PNG' button."""

    def __init__(self, plot: ScreePlot, file_name: str, default_dir: str, note: str = "", parent=None):
        super().__init__(parent)
        self.plot, self.file_name, self.default_dir = plot, file_name, default_dir
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        v.addWidget(plot, 1)
        if note:
            lab = QLabel(note)
            lab.setWordWrap(True)
            lab.setStyleSheet("color:#5f6368;")
            v.addWidget(lab)
        row = QHBoxLayout()
        b = QPushButton("Save as PNG…")
        b.clicked.connect(self.save_png)
        row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

    def save_png(self):
        default = os.path.join(self.default_dir, self.file_name)
        path, _ = QFileDialog.getSaveFileName(self, "Save plot", default, "PNG image (*.png)")
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if not self.plot.to_image().save(path):
            QMessageBox.warning(self, "Save plot", "The image could not be saved.")
