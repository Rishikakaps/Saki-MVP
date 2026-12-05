"""Real Qt drop and pointer regression tests for the native planning surface."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QDragEnterEvent, QDragMoveEvent, QDropEvent, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton
from desktop.theme import apply_theme
from desktop.ui import Window
from desktop.workspace import Workspace

app = QApplication.instance() or QApplication([])


class BoardInteractions(unittest.TestCase):
    def setUp(self):
        # Reproduce the original failure: dark system surfaces with hard-coded dark text.
        dark = QPalette()
        dark.setColor(QPalette.Window, QColor("#212121"))
        dark.setColor(QPalette.Base, QColor("#242424"))
        app.setPalette(dark)
        apply_theme(app)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws = Workspace(Path(self.temp.name) / "local.sqlite")
        self.window = Window(self.ws)
        self.window.show()
        self.addCleanup(self.window.close)
        self.window.paper_timer.stop()
        self.window.periodic.stop()
        app.processEvents()
        self.board = self.window.canvas

    def drop_template(self, where):
        item = self.window.palette.item(0)
        mime = self.window.palette.mimeData([item])
        target = self.board.viewport()
        for event in (
            QDragEnterEvent(where, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier),
            QDragMoveEvent(where, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier),
            QDropEvent(
                QPointF(where), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier
            ),
        ):
            QApplication.sendEvent(target, event)
            self.assertTrue(event.isAccepted(), type(event).__name__)
        app.processEvents()
        return self.ws.draft["groups"][-1]["id"]

    def drag(self, a, b):
        view = self.board.viewport()
        start, end = self.board.mapFromScene(a), self.board.mapFromScene(b)
        QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(view, (start + end) / 2)
        QTest.mouseMove(view, end)
        QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, end)
        app.processEvents()

    def test_group_wire_and_persistence(self):
        gid = self.drop_template(QPoint(42, 55))
        nodes = self.ws.draft["nodes"]
        cards = {n["kind"]: n["id"] for n in nodes}
        self.assertEqual(len(self.board.frames), 1)
        self.assertTrue(all(n["group"] == gid for n in nodes))
        self.assertEqual(len(set((n["x"], n["y"]) for n in nodes)), len(nodes))
        self.board.fitInView(self.board.sceneRect(), Qt.KeepAspectRatio)

        def connect(a, b):
            self.drag(
                self.board.cards[cards[a]].output.scenePos(),
                self.board.cards[cards[b]].input.scenePos(),
            )

        connect("block", "wash")
        self.assertIn([cards["block"], cards["wash"]], self.ws.draft["edges"])
        count = len(self.ws.state["audit"])
        connect("wash", "block")
        connect("block", "wash")
        self.assertEqual(len(self.ws.state["audit"]), count)
        connect("sample", "wash")
        self.window.inspect_node(cards["wash"])
        next(
            b
            for b in self.window.inspect.findChildren(QPushButton)
            if b.text() == "Save fields"
        ).click()
        for source in ("sample", "block"):
            self.assertIn([cards[source], cards["wash"]], self.ws.draft["edges"])
        positions = {n["id"]: (n["x"], n["y"]) for n in nodes}
        frame = self.board.frames[gid]
        header = frame.mapToScene(QPointF(50, 20))
        self.drag(header, header + QPointF(24, 18))
        offsets = {
            (n["x"] - positions[n["id"]][0], n["y"] - positions[n["id"]][1])
            for n in self.ws.draft["nodes"]
        }
        self.assertEqual(len(offsets), 1)
        self.assertNotIn((0, 0), offsets)
        reopened = Workspace(Path(self.temp.name) / "local.sqlite")
        self.addCleanup(reopened.db.close)
        self.assertEqual(reopened.draft, self.ws.draft)

    def test_formats_and_contrast(self):
        for fmt in ("Sandwich", "Direct", "Indirect", "Competitive"):
            self.window.format.setCurrentText(fmt)
            gid = self.drop_template(QPoint(50, 40))
            self.assertEqual(self.board.frames[gid].group["format"], fmt)
        self.window.inspect_node(self.ws.draft["nodes"][0]["id"])
        self.window.format.showPopup()
        app.processEvents()

        def luminance(color):
            values = [
                v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                for v in color.getRgbF()[:3]
            ]
            return sum(v * w for v, w in zip(values, (0.2126, 0.7152, 0.0722)))

        def contrast(widget, fg, bg):
            p = widget.palette()
            values = sorted([luminance(p.color(role)) for role in (fg, bg)])
            self.assertGreaterEqual((values[1] + 0.05) / (values[0] + 0.05), 4.5)

        contrast(self.window.inspect.widget(), QPalette.WindowText, QPalette.Window)
        contrast(self.window.format.view(), QPalette.Text, QPalette.Base)
        contrast(
            self.window.format.view(), QPalette.HighlightedText, QPalette.Highlight
        )
        self.window.format.hidePopup()


if __name__ == "__main__":
    unittest.main()
