"""Dialog: suggest a CFA model from an EFA solution. The researcher reviews and
confirms the suggestion; only then is a new CFA input created. Nothing is run.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..efa_to_cfa import EXCLUDE, build_cfa_input, factor_warnings, suggest, valid_factor_name

STRONG = QColor("#D2E3FC")
WARN = QColor("#B3261E")


def _as_rows(m):
    return [r if isinstance(r, list) else [r] for r in (m or [])]


class SuggestCfaDialog(QDialog):
    def __init__(self, parent, job, result, efa_input_text, efa_input_name):
        super().__init__(parent)
        self.setWindowTitle("Suggest CFA model from the EFA")
        self.job, self.result = job, result
        self.efa_input_text, self.efa_input_name = efa_input_text, efa_input_name
        efa = result.get("efa") or {}
        self.items = efa.get("items") if isinstance(efa.get("items"), list) else [efa.get("items")]
        self.solutions = {s["nfactors"]: s for s in efa.get("solutions") or []
                          if s.get("converged") and s.get("loadings") is not None and s["nfactors"] >= 1}
        self.created_text = None
        self.sugg = []
        self.resize(880, 640)

        v = QVBoxLayout(self)
        intro = QLabel("<b>Latentio suggests a CFA model; you decide.</b> Review the placement of every item, "
                       "change it where your theory says otherwise, and name the factors. Pressing "
                       "<b>Create CFA input</b> opens a new input with this model. <b>Nothing is run</b>: "
                       "check the input and press Run yourself.")
        intro.setWordWrap(True)
        v.addWidget(intro)

        form = QFormLayout()
        self.sol_box = QComboBox()
        pa = (efa.get("parallel") or {}).get("suggested")
        for k in sorted(self.solutions):
            label = f"{k} factor(s)" + ("   - suggested by parallel analysis" if k == pa else "")
            self.sol_box.addItem(label, k)
        default = pa if pa in self.solutions else (max(self.solutions) if self.solutions else None)
        if default is not None:
            self.sol_box.setCurrentIndex(sorted(self.solutions).index(default))
        self.thr = QDoubleSpinBox()
        self.thr.setRange(0.10, 0.90)
        self.thr.setSingleStep(0.05)
        self.thr.setDecimals(2)
        self.thr.setValue(0.40)
        self.thr.setToolTip("Items with all loadings below this value are suggested to be left out")
        form.addRow("EFA solution:", self.sol_box)
        form.addRow("Loading threshold:", self.thr)
        v.addLayout(form)

        self.names_row = QHBoxLayout()
        names_w = QWidget()
        names_w.setLayout(self.names_row)
        v.addWidget(QLabel("Factor names (letters, digits and _, at most 8 characters):"))
        v.addWidget(names_w)
        self.name_edits: list[QLineEdit] = []

        self.table = QTableWidget()
        self.table.verticalHeader().setVisible(False)
        v.addWidget(self.table, 1)

        self.warn_label = QLabel()
        self.warn_label.setWordWrap(True)
        self.warn_label.setStyleSheet("color:#B3261E;")
        v.addWidget(self.warn_label)

        self.half_box = QCheckBox()
        if job.split_half:
            other = 3 - job.split_half
            self.half_box.setText(f"Run the CFA on the other half of the cases (SPLITHALF = {other}), "
                                  f"not used by the EFA - recommended")
            self.half_box.setChecked(True)
        else:
            self.half_box.setText("The EFA used all cases (no SPLITHALF), so the CFA will use the same data; "
                                  "the input will note that its fit is optimistic.")
            self.half_box.setEnabled(False)
        v.addWidget(self.half_box)

        bb = QDialogButtonBox()
        self.ok = bb.addButton("Create CFA input", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self._create)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

        self.sol_box.currentIndexChanged.connect(self._rebuild)
        self.thr.valueChanged.connect(self._rebuild)
        self._rebuild()

    # ------------------------------------------------------------------
    def _k(self):
        return self.sol_box.currentData()

    def _names(self):
        return [e.text().strip().upper() or f"F{i + 1}" for i, e in enumerate(self.name_edits)]

    def _rebuild(self):
        k = self._k()
        if k is None:
            return
        # factor name fields (keep names typed so far)
        old = [e.text() for e in self.name_edits]
        while self.names_row.count():
            w = self.names_row.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.name_edits = []
        for j in range(k):
            e = QLineEdit(old[j] if j < len(old) and old[j] else f"F{j + 1}")
            e.setMaxLength(8)
            e.setMaximumWidth(110)
            e.textChanged.connect(self._names_changed)
            self.names_row.addWidget(QLabel(f"{j + 1}:"))
            self.names_row.addWidget(e)
            self.name_edits.append(e)
        self.names_row.addStretch(1)

        sol = self.solutions[k]
        L = _as_rows(sol["loadings"])
        self.sugg = suggest(self.items, L, self.thr.value(), self._names())
        names = self._names()
        heads = ["Item"] + [f"{j + 1}" for j in range(k)] + ["Suggested factor", "Note"]
        self.table.clear()
        self.table.setColumnCount(len(heads))
        self.table.setHorizontalHeaderLabels(heads)
        self.table.setRowCount(len(self.sugg))
        hdr = self.table.horizontalHeader()
        for c in range(len(heads)):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(len(heads) - 1, QHeaderView.Stretch)
        bold = QFont(self.font())
        bold.setBold(True)
        for i, s in enumerate(self.sugg):
            it = QTableWidgetItem(s.item)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 0, it)
            for j, val in enumerate(s.loadings):
                cell = QTableWidgetItem(f"{val:.3f}")
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                if abs(val) >= self.thr.value():
                    cell.setBackground(QBrush(STRONG))
                if j == s.best:
                    cell.setFont(bold)
                self.table.setItem(i, 1 + j, cell)
            box = QComboBox()
            for j, n in enumerate(names):
                box.addItem(n, j)
            box.addItem("— leave out —", EXCLUDE)
            box.setCurrentIndex(k if s.factor == EXCLUDE else s.factor)
            box.currentIndexChanged.connect(lambda _=0, row=i, b=box: self._moved(row, b))
            self.table.setCellWidget(i, 1 + k, box)
            note = QTableWidgetItem("; ".join(s.notes))
            note.setFlags(note.flags() & ~Qt.ItemIsEditable)
            if s.notes:
                note.setForeground(QBrush(WARN))
            self.table.setItem(i, 2 + k, note)
        self._update_warnings()

    def _names_changed(self):
        names = self._names()
        k = self._k()
        for i in range(self.table.rowCount()):
            box = self.table.cellWidget(i, 1 + k)
            if box is None:
                continue
            for j, n in enumerate(names):
                box.setItemText(j, n)
        self._update_warnings()

    def _moved(self, row, box):
        self.sugg[row].factor = box.currentData()
        self._update_warnings()

    def _update_warnings(self):
        names = self._names()
        warns = factor_warnings(self.sugg, names)
        bad = [n for n in names if not valid_factor_name(n)]
        if bad:
            warns.insert(0, "Invalid factor name(s): " + ", ".join(bad))
        if len(set(names)) < len(names):
            warns.insert(0, "Two factors have the same name.")
        clash = [n for n in names if n in self.items]
        if clash:
            warns.insert(0, "A factor name is also a variable name: " + ", ".join(clash))
        n_used = sum(1 for s in self.sugg if s.factor != EXCLUDE)
        if n_used == 0:
            warns.insert(0, "No items are left in the model.")
        self.warn_label.setText("\n".join("⚠ " + w for w in warns))
        blocking = bool(bad) or len(set(names)) < len(names) or bool(clash) or n_used == 0
        self.ok.setEnabled(not blocking)

    def _create(self):
        names = self._names()
        warns = factor_warnings(self.sugg, names)
        if warns:
            ans = QMessageBox.question(self, "Suggest CFA model",
                                       "\n".join(warns) + "\n\nCreate the CFA input anyway?")
            if ans != QMessageBox.Yes:
                return
        self.created_text = build_cfa_input(self.job, self.efa_input_text, self.efa_input_name, self._k(),
                                            self.sugg, names, self.thr.value(), self.half_box.isChecked())
        self.accept()
