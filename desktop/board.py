"""Qt scene for the method board. A drag persists only on release, as one audit edit."""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QBrush, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
)
from .domain import BLOCKS


class Card(QGraphicsRectItem):
    def __init__(self, node, callback):
        super().__init__(0, 0, 184, 60)
        self.node = node
        self.callback = callback
        self.origin = None
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)
        self.setPos(node["x"], node["y"])
        self.setCursor(Qt.OpenHandCursor)
        self.setZValue(2)

    def paint(self, painter, option, widget=None):
        label, icon, color, _ = BLOCKS[self.node["kind"]]
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(
            QPen(
                QColor("#237467" if self.isSelected() else "#cad5d0"),
                2 if self.isSelected() else 1,
            )
        )
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(self.rect(), 7, 7)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(QRectF(10, 12, 32, 32), 6, 6)
        painter.setPen(QColor("#23453b"))
        painter.setFont(QFont("Sans Serif", 12, QFont.Bold))
        painter.drawText(QRectF(10, 12, 32, 32), Qt.AlignCenter, icon)
        painter.setFont(QFont("Sans Serif", 9, QFont.DemiBold))
        painter.drawText(QRectF(49, 10, 131, 23), Qt.AlignVCenter, label)
        painter.setPen(QColor("#62756d"))
        painter.setFont(QFont("Sans Serif", 8))
        painter.drawText(
            QRectF(49, 32, 130, 17),
            Qt.AlignVCenter,
            f'{sum(bool(v) for v in self.node["fields"].values())} fields recorded',
        )

    def mousePressEvent(self, e):
        self.origin = self.pos()
        self.setCursor(Qt.ClosedHandCursor)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self.setCursor(Qt.OpenHandCursor)
        if self.origin != self.pos():
            self.callback(self.node["id"], round(self.x()), round(self.y()))


class Board(QGraphicsView):
    moved = Signal(str, int, int)
    picked = Signal(str)
    dropped = Signal(str, int, int)

    def __init__(self):
        super().__init__()
        self.area = QGraphicsScene(self)
        self.setScene(self.area)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setAcceptDrops(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setBackgroundBrush(QColor("#f5f7f4"))
        self.setMinimumSize(230, 190)
        self.area.selectionChanged.connect(self.selection)

    def selection(self):
        cards = self.area.selectedItems()
        if cards and isinstance(cards[0], Card):
            self.picked.emit(cards[0].node["id"])

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        painter.setPen(QPen(QColor("#d4ded8"), 1.5))
        # Iterate only over the exposed viewport, even when a plan extends off-screen.
        left = int(rect.left()) // 20 * 20
        top = int(rect.top()) // 20 * 20
        points = [
            QPointF(x, y)
            for x in range(left, int(rect.right()) + 1, 20)
            for y in range(top, int(rect.bottom()) + 1, 20)
        ]
        if points:
            painter.drawPoints(points)

    def show_plan(self, plan, selected=""):
        self.area.clear()
        nodes = {n["id"]: n for n in plan["nodes"]}
        for a, b in plan["edges"]:
            if a in nodes and b in nodes:
                p, q = nodes[a], nodes[b]
                self.area.addLine(
                    p["x"] + 92,
                    p["y"] + 30,
                    q["x"] + 92,
                    q["y"] + 30,
                    QPen(QColor("#6f998c"), 2),
                )
        for node in nodes.values():
            card = Card(node, self.moved.emit)
            self.area.addItem(card)
            if node["id"] == selected:
                card.setSelected(True)
        if not nodes:
            hint = self.area.addSimpleText(
                "Drag a block here to start your method.", QFont("Sans Serif", 13)
            )
            hint.setBrush(QBrush(QColor("#657970")))
            hint.setPos(35, 52)
        bounds = self.area.itemsBoundingRect().adjusted(-24, -24, 44, 44)
        self.area.setSceneRect(bounds.united(QRectF(0, 0, 620, 330)))

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-saki-block"):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat("application/x-saki-block"):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if not event.mimeData().hasFormat("application/x-saki-block"):
            return super().dropEvent(event)
        kind = bytes(event.mimeData().data("application/x-saki-block")).decode()
        if kind in BLOCKS:
            pos = self.mapToScene(event.position().toPoint())
            self.dropped.emit(kind, round(pos.x()), round(pos.y()))
            event.acceptProposedAction()
