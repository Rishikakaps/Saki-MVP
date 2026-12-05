"""Desktop composition root. Widgets ask Workspace to make edits, then redraw its saved state."""

import base64
from copy import deepcopy
import csv
import json
import subprocess
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QMimeData, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QDrag, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QAbstractItemView,
)
from . import dialogs, evidence
from .account import Jobs, Sharing
from .board import Board
from .assay_group import TEMPLATE_PREFIX, CARD_HEIGHT, insert_group
from .domain import (
    BLOCKS,
    FORMATS,
    WELLS,
    changes,
    commit,
    connections_valid,
    issues,
    new_node,
    now,
    uid,
)
from .imports import preview


class Palette(QListWidget):
    def mimeData(self, items):
        mime = QMimeData()
        if items:
            mime.setData(
                "application/x-saki-block", items[0].data(Qt.UserRole).encode()
            )
        return mime

    def startDrag(self, _):
        if not self.currentItem():
            return
        mime = self.mimeData([self.currentItem()])
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.CopyAction)


def button(label, fn):
    b = QPushButton(label)
    b.clicked.connect(fn)
    return b


def widget_layout(cls=QVBoxLayout):
    widget = QWidget()
    return widget, cls(widget)


class Window(QMainWindow):
    def __init__(self, ws):
        super().__init__()
        self.ws = ws
        self.selected = ""
        self.loading = False
        self.jobs = Jobs(self)
        self.team = Sharing(self)
        self.paper_cache = {}
        self.request_no = 0
        self.setWindowTitle("SAKI Studio")
        self.resize(1240, 780)
        root, outer = widget_layout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(root)
        header, row = widget_layout(QHBoxLayout)
        header.setObjectName("header")
        outer.addWidget(header)
        name = QLabel("SAKI   /   Method Studio")
        name.setObjectName("brand")
        row.addWidget(name)
        row.addStretch()
        row.addWidget(button("Team workspace", self.team.dialog))
        work = QSplitter()
        outer.addWidget(work, 1)
        side, rail = widget_layout()
        side.setObjectName("rail")
        side.setMinimumWidth(168)
        work.addWidget(side)
        rail.addWidget(QLabel("METHOD LIBRARY"))
        self.format = QComboBox()
        self.format.addItems(FORMATS)
        rail.addWidget(self.format)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a block")
        rail.addWidget(self.find)
        self.palette = Palette()
        self.palette.setDragEnabled(True)
        rail.addWidget(self.palette, 1)
        rail.addWidget(button("New method…", self.new_method))
        rail.addWidget(button("Add selected block", self.add_selected))
        rail.addWidget(button("Import a file…", self.import_file))
        rail.addWidget(button("Bench calculations", self.calculator))
        middle, center = widget_layout()
        work.addWidget(middle)
        top = QHBoxLayout()
        center.addLayout(top)
        self.title = QLabel()
        self.title.setObjectName("title")
        top.addWidget(self.title)
        top.addStretch()
        self.branches = QComboBox()
        top.addWidget(self.branches)
        top.addWidget(button("Branch…", self.fork))
        top.addWidget(button("Commit…", self.commit))
        self.tabs = QTabWidget()
        center.addWidget(self.tabs, 1)
        page, boardlayout = widget_layout()
        self.tabs.addTab(page, "Method board")
        boardtools = QHBoxLayout()
        boardlayout.addLayout(boardtools)
        boardtools.addWidget(button("Use format template", self.add_template))
        boardtools.addWidget(button("Rename", self.rename))
        boardtools.addStretch()
        boardtools.addWidget(button("−", lambda: self.canvas.scale(0.85, 0.85)))
        boardtools.addWidget(button("+", lambda: self.canvas.scale(1.15, 1.15)))
        boardtools.addWidget(
            button(
                "Fit",
                lambda: self.canvas.fitInView(
                    self.canvas.sceneRect(), Qt.KeepAspectRatio
                ),
            )
        )
        self.canvas = Board()
        boardlayout.addWidget(self.canvas, 1)
        self.plate_page, pl = widget_layout()
        self.tabs.addTab(self.plate_page, "Plate map")
        controls = QHBoxLayout()
        pl.addLayout(controls)
        for label, fn in [
            ("Generate", self.gen_plate),
            ("Save template", self.save_template),
            ("Use template", self.use_template),
            ("Reference image", self.show_image),
        ]:
            controls.addWidget(button(label, fn))
        self.plate = QTableWidget(8, 12)
        self.plate.setHorizontalHeaderLabels([str(i) for i in range(1, 13)])
        self.plate.setVerticalHeaderLabels(list("ABCDEFGH"))
        self.plate.setEditTriggers(QAbstractItemView.NoEditTriggers)
        pl.addWidget(self.plate)
        review, layout = widget_layout()
        self.tabs.addTab(review, "Issues")
        self.findings = QListWidget()
        layout.addWidget(self.findings)
        layout.addWidget(button("Open selected issue", self.open_issue))
        literature, layout = widget_layout()
        self.tabs.addTab(literature, "Literature")
        self.evidence_status = QLabel("Checking literature…")
        layout.addWidget(self.evidence_status)
        self.papers = QListWidget()
        layout.addWidget(self.papers)
        layout.addWidget(button("Open selected source", self.open_paper))
        layout.addWidget(button("Attach reviewed source…", self.attach_source))
        layout.addWidget(
            button(
                "Search in Google Scholar",
                lambda: QDesktopServices.openUrl(
                    QUrl(
                        "https://scholar.google.com/scholar?q="
                        + quote(self.ws.draft["format"] + " ELISA validation")
                    )
                ),
            )
        )
        history, layout = widget_layout()
        self.tabs.addTab(history, "History")
        self.history = QListWidget()
        layout.addWidget(self.history)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        for label, fn in [
            ("Inspect", self.inspect_commit),
            ("Mark working", self.mark_working),
            ("Restore", self.restore),
            ("Review branch", self.review_branch),
            ("Audit log", self.audit),
        ]:
            actions.addWidget(button(label, fn))
        bench, layout = widget_layout()
        self.tabs.addTab(bench, "Bench sheet")
        self.bench = QPlainTextEdit()
        self.bench.setReadOnly(True)
        layout.addWidget(self.bench)
        tools = QHBoxLayout()
        layout.addLayout(tools)
        for label, fn in [
            ("Observation", self.observe),
            ("Save bench sheet", self.export_bench),
            ("Plate CSV", self.export_csv),
            ("Backup", self.backup),
        ]:
            tools.addWidget(button(label, fn))
        self.inspect = QScrollArea()
        self.inspect.setWidgetResizable(True)
        self.inspect.setMinimumWidth(185)
        work.addWidget(self.inspect)
        work.setSizes([205, 775, 260])
        self.statusBar().showMessage("Personal workspace · saved on this device")
        self.format.currentTextChanged.connect(self.set_format)
        self.branches.currentTextChanged.connect(self.switch)
        self.find.textChanged.connect(self.library)
        self.palette.itemDoubleClicked.connect(lambda _: self.add_selected())
        self.canvas.dropped.connect(self.add)
        self.canvas.moved.connect(self.move)
        self.canvas.group_moved.connect(self.move_group)
        self.canvas.linked.connect(self.connect_steps)
        self.canvas.hint.connect(self.message)
        self.canvas.picked.connect(self.inspect_node)
        self.findings.itemDoubleClicked.connect(lambda _: self.open_issue())
        self.plate.cellDoubleClicked.connect(self.edit_well)
        self.papers.itemDoubleClicked.connect(lambda _: self.open_paper())
        self.paper_timer = QTimer(self)
        self.paper_timer.setSingleShot(True)
        self.paper_timer.timeout.connect(self.discover)
        self.periodic = QTimer(self)
        self.periodic.timeout.connect(self.discover)
        self.periodic.start(300000)
        self.refresh()

    def message(self, m):
        self.statusBar().showMessage(m)

    def warn(self, msg):
        QMessageBox.warning(self, "SAKI Studio", str(msg))

    def ask(self, title, label, value=""):
        text, ok = QInputDialog.getText(self, title, label, text=value)
        return text.strip() if ok else None

    def run(self, fn):
        try:
            fn()
        except Exception as exc:
            self.warn(exc)
        self.refresh()

    def edit(self, reason, fn):
        def apply():
            with self.ws.edit(reason):
                fn()

        self.run(apply)

    def library(self, *_):
        self.palette.clear()
        fmt = self.ws.draft["format"]
        title = fmt + " ELISA"
        if self.find.text().casefold() in ("Standard assay " + title).casefold():
            item = QListWidgetItem(title + "\nStandard assay · drag to board")
            item.setData(Qt.UserRole, TEMPLATE_PREFIX + fmt)
            item.setToolTip("Insert the complete assay with arranged, editable steps")
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            item.setBackground(QColor("#d9ece0"))
            self.palette.addItem(item)
        special = {k for group in FORMATS.values() for k in group}
        for key, (label, icon, color, _) in BLOCKS.items():
            if (
                key in special
                and key not in FORMATS[fmt]
                or self.find.text().casefold() not in label.casefold()
            ):
                continue
            item = QListWidgetItem(icon + "   " + label)
            item.setData(Qt.UserRole, key)
            self.palette.addItem(item)

    def refresh(self):
        self.loading = True
        p = self.ws.draft
        self.title.setText(p["title"])
        self.format.setCurrentText(p["format"])
        self.branches.clear()
        self.branches.addItems(self.ws.state["branches"])
        self.branches.setCurrentText(self.ws.branch)
        self.library()
        self.canvas.show_plan(p, self.selected)
        self.inspect_node(self.selected)
        self.findings.clear()
        for issue in issues(p):
            item = QListWidgetItem(issue[3] + "  ·  " + issue[2])
            item.setData(Qt.UserRole, issue)
            self.findings.addItem(item)
        self.tabs.setTabText(2, f"Issues ({self.findings.count()})")
        for i, well in enumerate(WELLS):
            label = p["wells"].get(well, "")
            item = QTableWidgetItem(label)
            item.setToolTip(well + " · " + label)
            if label:
                item.setBackground(QColor("#d7e9de"))
            self.plate.setItem(i // 12, i % 12, item)
        self.history.clear()
        branch = self.ws.state["branches"][self.ws.branch]
        cid = branch["head"]
        seen = set()
        while cid and cid not in seen:
            seen.add(cid)
            record = self.ws.state["commits"][cid]
            item = QListWidgetItem(
                record["message"]
                + "   ·   "
                + cid[:8]
                + ("   ✓ working" if branch.get("working") == cid else "")
            )
            item.setData(Qt.UserRole, cid)
            self.history.addItem(item)
            cid = record.get("parent")
        self.bench.setPlainText(self.bench_text())
        self.loading = False
        self.paper_timer.start(800)

    def set_format(self, fmt):
        if self.loading or not fmt:
            return
        self.edit(
            "Changed ELISA format to " + fmt, lambda: self.ws.draft.update(format=fmt)
        )

    def switch(self, name):
        if self.loading or not name or name == self.ws.branch:
            return
        self.selected = ""
        self.run(lambda: self.ws.switch(name))

    def rename(self):
        v = self.ask("Name method", "Method name", self.ws.draft["title"])
        if v:
            self.edit("Renamed method", lambda: self.ws.draft.update(title=v))

    def add_template(self):
        if not self.ws.draft["nodes"]:
            self.add(TEMPLATE_PREFIX + self.ws.draft["format"], 20, 20)
        else:
            self.run(self.ws.fill)

    def add_selected(self):
        item = self.palette.currentItem()
        if item:
            self.add(item.data(Qt.UserRole))

    def add(self, kind, x=None, y=None):
        p = self.ws.draft
        if kind.startswith(TEMPLATE_PREFIX):
            fmt = kind[len(TEMPLATE_PREFIX) :]
            if x is None or y is None:
                x, y = 20, max(
                    (n["y"] + CARD_HEIGHT + 48 for n in p["nodes"]), default=20
                )
            self.tabs.setCurrentIndex(0)
            self.edit(
                "Inserted standard " + fmt + " ELISA group",
                lambda: insert_group(p, fmt, x, y),
            )
            return
        n = new_node(kind, len(p["nodes"]), x, y)
        self.selected = n["id"]
        self.edit("Added " + BLOCKS[kind][0], lambda: p["nodes"].append(n))

    def node(self, ident):
        return next((n for n in self.ws.draft["nodes"] if n["id"] == ident), None)

    def move(self, ident, x, y):
        def save():
            n = self.node(ident)
            if n:
                self.edit("Moved " + BLOCKS[n["kind"]][0], lambda: n.update(x=x, y=y))

        QTimer.singleShot(0, save)

    def move_group(self, gid, dx, dy):
        # Finish the native mouse event before rebuilding the scene and deleting its items.
        def save():
            def translate():
                for n in self.ws.draft["nodes"]:
                    if n.get("group") == gid:
                        n["x"] += dx
                        n["y"] += dy

            self.edit("Moved ELISA group", translate)

        QTimer.singleShot(0, save)

    def connect_steps(self, source, target):
        p = self.ws.draft
        if source == target:
            self.message("Choose a different step for the end of the arrow.")
            return
        if [source, target] in p["edges"]:
            self.message("These steps are already connected.")
            return
        proposed = [*p["edges"], [source, target]]
        if not connections_valid(proposed):
            self.message("That arrow would create a circular dependency.")
            return
        self.edit(
            "Connected "
            + BLOCKS[self.node(source)["kind"]][0]
            + " to "
            + BLOCKS[self.node(target)["kind"]][0],
            lambda: p.update(edges=proposed),
        )

    def inspect_node(self, ident):
        self.selected = ident
        n = self.node(ident)
        pane, layout = widget_layout()
        pane.setObjectName("inspectorPane")
        layout.addWidget(QLabel("STEP INSPECTOR"))
        if not n:
            note = QLabel("Select a block to see its fields and dependencies.")
            note.setWordWrap(True)
            layout.addWidget(note)
            layout.addStretch()
            self.inspect.setWidget(pane)
            return
        layout.addWidget(QLabel(BLOCKS[n["kind"]][0]))
        self.entries = {}
        for key in BLOCKS[n["kind"]][3]:
            layout.addWidget(QLabel(key))
            field = QLineEdit(str(n["fields"].get(key, "")))
            self.entries[key] = field
            layout.addWidget(field)
        if n["fields"].get("Imported"):
            clip = QLabel(n["fields"]["Imported"])
            clip.setWordWrap(True)
            layout.addWidget(clip)
        layout.addWidget(QLabel("Depends on"))
        p = self.ws.draft
        # Multiple upstream steps can feed one card. Ordinary field edits must keep every wire.
        dependencies = QListWidget()
        dependencies.setMaximumHeight(116)
        parents = {a for a, b in p["edges"] if b == ident}
        for other in p["nodes"]:
            if other["id"] == ident:
                continue
            item = QListWidgetItem(BLOCKS[other["kind"]][0] + " · " + other["id"][:5])
            item.setData(Qt.UserRole, other["id"])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if other["id"] in parents else Qt.Unchecked)
            dependencies.addItem(item)
        layout.addWidget(dependencies)
        why = QLineEdit()
        why.setPlaceholderText("Reason for this edit")
        layout.addWidget(why)

        def save():
            edits = {k: w.text().strip() for k, w in self.entries.items()}
            chosen = {
                dependencies.item(i).data(Qt.UserRole)
                for i in range(dependencies.count())
                if dependencies.item(i).checkState() == Qt.Checked
            }
            edges = [
                edge for edge in p["edges"] if edge[1] != ident or edge[0] in chosen
            ]
            edges.extend([parent, ident] for parent in sorted(chosen - parents))
            if not connections_valid(edges):
                self.warn("This dependency would create a cycle.")
                return

            def apply():
                n["fields"].update(edits)
                p["edges"] = edges

            self.edit(why.text().strip() or "Updated " + BLOCKS[n["kind"]][0], apply)

        layout.addWidget(button("Save fields", save))

        def remove():
            if (
                QMessageBox.question(
                    self, "Remove block", "Remove this block and its connections?"
                )
                != QMessageBox.Yes
            ):
                return

            def apply():
                p["nodes"].remove(n)
                gid = n.get("group")
                if gid and not any(step.get("group") == gid for step in p["nodes"]):
                    p["groups"] = [g for g in p.get("groups", []) if g["id"] != gid]
                p["edges"] = [edge for edge in p["edges"] if ident not in edge]

            self.selected = ""
            self.edit("Removed " + BLOCKS[n["kind"]][0], apply)

        layout.addWidget(button("Remove block", remove))
        layout.addStretch()
        self.inspect.setWidget(pane)

    def open_issue(self):
        item = self.findings.currentItem()
        if not item:
            return
        ident, field, _, _ = item.data(Qt.UserRole)
        if ident == "calc":
            self.calculator(focus=field)
            return
        self.tabs.setCurrentIndex(0)
        if ident in BLOCKS:
            self.add(ident)
            return
        self.selected = ident
        self.refresh()
        if field in getattr(self, "entries", {}):
            self.entries[field].setFocus()

    def new_method(self):
        name = self.ask("New method board", "Method name")
        if name:
            self.run(lambda: self.ws.fork(name, fresh=True))

    def fork(self):
        name = self.ask("Branch from current draft", "New branch name")
        if name:
            self.run(lambda: self.ws.fork(name))

    def commit(self):
        reason = self.ask("Commit revision", "What changed and why?")
        if reason:
            self.edit(reason, lambda: commit(self.ws.state, self.ws.branch, reason))

    def selected_commit(self):
        item = self.history.currentItem()
        return item.data(Qt.UserRole) if item else None

    def inspect_commit(self):
        cid = self.selected_commit()
        if cid:
            dialogs.text_dialog(
                self,
                "Saved revision",
                json.dumps(self.ws.state["commits"][cid], indent=2, ensure_ascii=False),
            )

    def mark_working(self):
        cid = self.selected_commit()
        if cid:
            self.edit(
                "Marked " + cid[:8] + " as working",
                lambda: self.ws.state["branches"][self.ws.branch].update(working=cid),
            )

    def restore(self):
        cid = self.selected_commit()
        if not cid:
            return

        def apply():
            self.ws.state["branches"][self.ws.branch]["draft"] = deepcopy(
                self.ws.state["commits"][cid]["plan"]
            )
            commit(self.ws.state, self.ws.branch, "Restored " + cid[:8])

        if (
            QMessageBox.question(
                self, "Restore revision", "Save this historical plan as a new commit?"
            )
            == QMessageBox.Yes
        ):
            self.edit("Restored revision " + cid[:8], apply)

    def review_branch(self):
        source = self.ws.branch
        if source == "main":
            self.message("Switch to the branch you want to review.")
            return
        delta = changes(self.ws.state["branches"]["main"]["draft"], self.ws.draft)
        dialogs.text_dialog(
            self,
            "Changes against main",
            json.dumps(delta, ensure_ascii=False, indent=2),
        )
        choice, ok = QInputDialog.getItem(
            self,
            "Owner review",
            "Review decision",
            ["Keep as approved branch", "Replace main with reviewed draft"],
            editable=False,
        )
        if ok:
            self.run(lambda: self.ws.adopt(source, choice.startswith("Replace")))

    def audit(self):
        dialogs.text_dialog(
            self,
            "Workspace audit",
            json.dumps(self.ws.state.get("audit", []), indent=2, ensure_ascii=False),
        )

    def gen_plate(self):
        labels = self.ask(
            "Generate plate", "Sample labels separated by commas", "Sample 1, Sample 2"
        )
        if not labels:
            return
        reps, ok = QInputDialog.getInt(
            self, "Replicates", "Replicates per label", 2, 1, 96
        )
        if not ok:
            return
        labels = ["Blank", "Reference control"] + [
            v.strip() for v in labels.split(",") if v.strip()
        ]
        if len(labels) * reps > 96:
            self.warn("These labels and replicates require more than 96 wells.")
            return
        if (
            self.ws.draft["wells"]
            and QMessageBox.question(
                self, "Generate plate", "Replace the current well assignments?"
            )
            != QMessageBox.Yes
        ):
            return
        values = [label for label in labels for _ in range(reps)]
        self.edit(
            "Generated plate from sample labels and replicates",
            lambda: self.ws.draft.update(wells=dict(zip(WELLS, values)), plateImage=""),
        )

    def edit_well(self, row, col):
        well = WELLS[row * 12 + col]
        label = self.ask(
            "Well " + well, "Assignment", self.ws.draft["wells"].get(well, "")
        )
        if label is None:
            return

        def apply():
            if label:
                self.ws.draft["wells"][well] = label
            else:
                self.ws.draft["wells"].pop(well, None)

        self.edit("Changed assignment at " + well, apply)

    def save_template(self):
        if self.team.space and self.ws.actor != self.ws.record["owner"]:
            self.warn("Only the owner can update the shared template.")
            return
        p = self.ws.draft
        self.edit(
            "Saved standard 96-well template",
            lambda: self.ws.state.update(
                template={
                    "wells": deepcopy(p["wells"]),
                    "image": p.get("plateImage", ""),
                }
            ),
        )

    def use_template(self):
        t = self.ws.state.get("template")
        if not t:
            self.message(
                "No standard template saved. Generate or import a layout first."
            )
            return
        self.edit(
            "Applied standard 96-well template",
            lambda: self.ws.draft.update(
                wells=deepcopy(t["wells"]), plateImage=t["image"]
            ),
        )

    def show_image(self):
        data = self.ws.draft.get("plateImage", "")
        if not data:
            self.message("No reference image attached.")
            return
        pix = QPixmap()
        pix.loadFromData(base64.b64decode(data.partition(",")[2]))
        dlg = QDialog(self)
        dlg.setWindowTitle("Plate reference")
        layout = QVBoxLayout(dlg)
        label = QLabel()
        label.setPixmap(
            pix.scaled(820, 620, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )
        layout.addWidget(label)
        dlg.exec()

    def calculator(self, checked=False, *, focus=""):
        values = dialogs.calculation(self, self.ws.draft["calc"], focus)
        if values is not None:
            self.edit(
                "Saved bench calculation inputs and units",
                lambda: self.ws.draft.update(calc=values),
            )

    def observe(self):
        note = self.ask("Bench observation", "Measured value or deviation")
        if note:
            self.edit(
                "Recorded bench observation",
                lambda: self.ws.draft["observed"].update({now(): note}),
            )

    def bench_text(self):
        p = self.ws.draft
        lines = [
            p["title"],
            p["format"]
            + " ELISA · "
            + self.ws.branch
            + " · "
            + self.ws.state["branches"][self.ws.branch]["head"][:8],
            "",
        ]
        for n in p["nodes"]:
            lines.append(BLOCKS[n["kind"]][0])
            lines.extend("  " + k + ": " + str(v) for k, v in n["fields"].items() if v)
        lines.extend(
            [
                "",
                "Well assignments",
                *(k + "   " + v for k, v in p["wells"].items()),
                "",
                "Bench calculation inputs",
            ]
        )
        lines.extend(k + "   " + str(v) for k, v in p.get("calc", {}).items() if str(v))
        if any(p["calc"].get(k) for k in ("c1", "c2", "v1", "v2")):
            from .bench import solve

            try:
                lines.append(solve(p["calc"])[2])
            except (ValueError, OSError, subprocess.SubprocessError):
                lines.append("Bench calculation unavailable")
        for title, values in [
            (
                "Reviewed literature",
                [
                    r["title"] + " — " + r["url"] + " — " + r["note"]
                    for r in p.get("evidence", [])
                ],
            ),
            ("Open issues", [v[2] for v in issues(p)]),
            ("Recorded exceptions", list(p.get("exceptions", {}).values())),
            ("Observations", list(p.get("observed", {}).values())),
        ]:
            lines.extend(["", title, *map(str, values)])
        return "\n".join(lines)

    def export_bench(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save bench sheet", "SAKI-bench.txt", "Text (*.txt);;PDF (*.pdf)"
        )
        if not path:
            return
        if path.lower().endswith(".pdf"):
            from PySide6.QtGui import QTextDocument
            from PySide6.QtPrintSupport import QPrinter

            printer = QPrinter()
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(path)
            document = QTextDocument()
            document.setPlainText(self.bench_text())
            document.print_(printer)
        else:
            Path(path).write_text(self.bench_text(), encoding="utf-8")

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export plate", "SAKI-plate.csv", "CSV (*.csv)"
        )
        if path:
            with open(path, "w", newline="", encoding="utf-8") as f:
                out = csv.writer(f)
                out.writerow(["Well", "Assignment"])
                out.writerows((w, self.ws.draft["wells"].get(w, "")) for w in WELLS)

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export workspace", "SAKI-workspace.json", "JSON (*.json)"
        )
        if path:
            Path(path).write_text(
                json.dumps(self.ws.state, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    def import_file(self):
        mode, ok = QInputDialog.getItem(
            self,
            "Import a file",
            "Use this file as",
            ["Method or SOP", "Plate map", "Calculation sheet"],
            editable=False,
        )
        if not ok:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a file",
            filter="Documents (*.csv *.xlsx *.docx *.txt *.md *.pdf *.png *.jpg *.jpeg *.webp)",
        )
        if not path:
            return
        api = None
        if (
            self.team.api
            and mode == "Method or SOP"
            and Path(path).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
        ):
            if (
                QMessageBox.question(
                    self,
                    "Document processing",
                    "Use your connected SAKI service for document reading and OCR? Choose No for local reading.",
                )
                == QMessageBox.Yes
            ):
                api = self.team.api

        def ready(candidate):
            p = self.ws.draft
            nodes = candidate["nodes"]
            wells = candidate["wells"]
            calc = candidate["calc"]
            image = candidate["image"]
            text = (
                f"{len(nodes)} candidate blocks · {len(wells)} well assignments · {len(calc)} calculator fields\n"
                + "\n".join(
                    BLOCKS[n["kind"]][0] + "  —  " + n["fields"]["Imported"][:90]
                    for n in nodes[:12]
                )
            )
            if image:
                text += "\nReference image attached. Assign its wells manually."
            if wells and p["wells"]:
                text += "\nApplying this map replaces the current assignments."
            if (
                QMessageBox.question(
                    self, "Review import", text + "\nApply to the current draft?"
                )
                != QMessageBox.Yes
            ):
                return
            standard = (
                (wells or image)
                and (not self.team.space or self.ws.actor == self.ws.record["owner"])
                and QMessageBox.question(
                    self,
                    "Standard plate",
                    "Reuse this as your standard 96-well template?",
                )
                == QMessageBox.Yes
            )

            def apply():
                for n in nodes:
                    pos = new_node(n["kind"], len(p["nodes"]))
                    n.update(x=pos["x"], y=pos["y"])
                    p["nodes"].append(n)
                if wells or image:
                    p.update(wells=wells, plateImage=image)
                if standard:
                    self.ws.state["template"] = {
                        "wells": deepcopy(wells),
                        "image": image,
                    }
                p["calc"].update(calc)
                p["files"].append(
                    {"name": candidate["source"], "type": mode, "at": now()}
                )

            self.edit("Applied reviewed import from " + candidate["source"], apply)

        # Pin import to the originating branch. A tab switch during OCR must not modify another draft.
        origin = (self.ws.key, self.ws.branch, self.ws.generation)

        def checked(candidate):
            if origin != (self.ws.key, self.ws.branch, self.ws.generation):
                self.message(
                    "Draft changed during import. Reopen the file to review it here."
                )
                return
            ready(candidate)

        self.jobs.submit(lambda: preview(path, mode, api), checked, self.warn)

    def discover(self):
        import time

        fmt = self.ws.draft["format"]
        api = self.team.api
        key = (api.base if api else "", fmt)
        self.request_no += 1
        request = self.request_no
        terms = " ".join(x[2] for x in issues(self.ws.draft)) or "controls calibration"

        def display(result):
            if request != self.request_no:
                return
            status, records = result
            self.evidence_status.setText(status + " · review applicability")
            self.papers.clear()
            for entry in evidence.rank(records, terms)[:10]:
                item = QListWidgetItem(
                    entry["title"] + "\n" + entry["provider"] + " · " + entry["access"]
                )
                item.setData(Qt.UserRole, entry)
                self.papers.addItem(item)

        if (
            key in self.paper_cache
            and time.monotonic() - self.paper_cache[key][0] < 300
        ):
            display(self.paper_cache[key][1])
            return
        self.papers.clear()
        self.evidence_status.setText("Checking indexed literature…")

        def done(result):
            self.paper_cache[key] = (time.monotonic(), result)
            display(result)

        def failed(_):
            if request == self.request_no:
                self.evidence_status.setText(
                    "Live index unavailable. You can still open Google Scholar."
                )

        self.jobs.submit(lambda: evidence.search(fmt, terms, api), done, failed)

    def attach_source(self):
        item = self.papers.currentItem()
        if not item:
            return
        note = self.ask(
            "Attach a reviewed source",
            "Passage location and why it applies to this method",
        )
        if not note:
            return
        entry = item.data(Qt.UserRole)
        ref = {key: entry[key] for key in ("title", "url", "provider", "access")}
        ref.update(
            id=uid(),
            note=note,
            step=self.selected or None,
            at=now(),
            baseRevision=self.ws.state["branches"][self.ws.branch]["head"],
        )
        self.edit(
            "Attached reviewed literature source",
            lambda: self.ws.draft.setdefault("evidence", []).append(ref),
        )

    def open_paper(self):
        item = self.papers.currentItem()
        if item:
            QDesktopServices.openUrl(QUrl(item.data(Qt.UserRole)["url"]))

    def closeEvent(self, e):
        self.jobs.close()
        self.ws.db.close()
        super().closeEvent(e)
