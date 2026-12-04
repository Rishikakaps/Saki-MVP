"""Dialogs use native widgets and return data to the workspace only after explicit acceptance."""

import csv
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)
from .bench import solve


def text_dialog(parent, title, text):
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.resize(680, 460)
    layout = QVBoxLayout(dlg)
    edit = QPlainTextEdit(text)
    edit.setReadOnly(True)
    layout.addWidget(edit)
    btn = QDialogButtonBox(QDialogButtonBox.Close)
    btn.rejected.connect(dlg.reject)
    layout.addWidget(btn)
    dlg.exec()


def calculation(parent, existing):
    dlg = QDialog(parent)
    dlg.setWindowTitle("Bench calculations")
    layout = QVBoxLayout(dlg)
    form = QFormLayout()
    layout.addLayout(form)
    layout.insertWidget(0, QLabel("Leave one dilution value blank to solve it."))
    fields = {}
    for key, label in [
        ("c1", "Stock concentration"),
        ("v1", "Stock volume"),
        ("c2", "Final concentration"),
        ("v2", "Final volume"),
    ]:
        row = QHBoxLayout()
        entry = QLineEdit(str(existing.get(key, "")))
        unit = QComboBox()
        unit.addItems(
            ["µL", "mL", "L"]
            if key[0] == "v"
            else ["µg/mL", "mg/mL", "ng/mL", "µM", "mM"]
        )
        unit.setCurrentText(existing.get(key + "u", unit.itemText(0)))
        row.addWidget(entry)
        row.addWidget(unit)
        form.addRow(label, row)
        fields[key] = entry
        fields[key + "u"] = unit
    for key, label in [
        ("wells", "Number of wells"),
        ("perWell", "Volume per well (µL)"),
        ("excess", "Excess (%)"),
    ]:
        fields[key] = QLineEdit(str(existing.get(key, "")))
        form.addRow(label, fields[key])
    answer = QLabel()
    answer.setWordWrap(True)
    layout.addWidget(answer)

    def values():
        return {
            k: w.currentText() if isinstance(w, QComboBox) else w.text().strip()
            for k, w in fields.items()
        }

    def calculate():
        v = values()
        try:
            status, key, msg = solve(v)
        except Exception as e:
            answer.setText(str(e))
            return
        if status == "INPUT":
            fields[key].setFocus()
        if any(v[k] for k in ("wells", "perWell", "excess")):
            try:
                import math

                wells = int(v["wells"])
                amount = float(v["perWell"])
                extra = float(v["excess"])
                if not (
                    1 <= wells <= 96
                    and amount > 0
                    and extra >= 0
                    and all(map(math.isfinite, [amount, extra]))
                ):
                    raise ValueError
                msg += f"\nShared mix: {wells*amount*(1+extra/100):.7g} µL"
            except ValueError:
                msg += "\nEnter a valid well count, per-well volume and excess."
        answer.setText(msg)

    check = QPushButton("Calculate")
    check.clicked.connect(calculate)
    layout.addWidget(check)
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    layout.addWidget(buttons)
    if dlg.exec() == QDialog.Accepted:
        return values()
