"""Native block canvas. Pointer gestures preview geometry; release emits one workspace edit."""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
)
from .assay_group import CARD_WIDTH as W, CARD_HEIGHT as H, TEMPLATE_PREFIX
from .domain import BLOCKS, FORMATS


class Port(QGraphicsEllipseItem):
    """The small visible socket has a larger pointer target for a trackpad."""

    def __init__(self, card, output):
        super().__init__(-10, -10, 20, 20, card)
        self.output = output
        self.node_id = card.node["id"]
        self.setPos(W if output else 0, H / 2)
        self.setCursor(Qt.CrossCursor)
        self.setToolTip(
            "Drag to an input to add a dependency"
            if output
            else "Input · receives a dependency"
        )
        self.setAcceptHoverEvents(True)

    def paint(self, painter, option, widget=None):
        painter.setPen(QPen(QColor("#17634f"), 2))
        painter.setBrush(QColor("#247960" if self.output else "#ffffff"))
        radius = 7 if self.isUnderMouse() else 5.5
        painter.drawEllipse(QPointF(0, 0), radius, radius)


class Card(QGraphicsRectItem):
    def __init__(self, node, board):
        super().__init__(0, 0, W, H)
        self.node, self.board, self.origin = node, board, None
        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setPos(node["x"], node["y"])
        self.setCursor(Qt.OpenHandCursor)
        self.setZValue(3)
        self.input, self.output = Port(self, False), Port(self, True)

    def paint(self, painter, option, widget=None):
        label, icon, color, _ = BLOCKS[self.node["kind"]]
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(
            QPen(
                QColor("#216b55" if self.isSelected() else "#8b9d92"),
                2 if self.isSelected() else 1,
            )
        )
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(self.rect(), 7, 7)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(QRectF(12, 16, 30, 32), 6, 6)
        painter.setPen(QColor("#17362b"))
        painter.setFont(QFont("Sans Serif", 12, QFont.Bold))
        painter.drawText(QRectF(12, 16, 30, 32), Qt.AlignCenter, icon)
        font = QFont("Sans Serif")
        font.setPixelSize(14)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.drawText(
            QRectF(49, 7, W - 59, 32), Qt.AlignVCenter | Qt.TextWordWrap, label
        )
        font.setPixelSize(12)
        font.setWeight(QFont.Normal)
        painter.setFont(font)
        painter.setPen(QColor("#42594e"))
        painter.drawText(
            QRectF(49, 40, W - 59, 21),
            Qt.AlignVCenter,
            f'{sum(bool(v) for v in self.node["fields"].values())} fields recorded',
        )

    def itemChange(self, change, value):
        result = super().itemChange(change, value)
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            self.board.update_wires(self.node["id"])
        return result

    def mousePressEvent(self, event):
        self.origin = self.pos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.origin != self.pos():
            self.board.moved.emit(self.node["id"], round(self.x()), round(self.y()))


class Frame(QGraphicsRectItem):
    """A template header moves all member cards together, including external wires."""

    def __init__(self, group, cards, board):
        bounds = cards[0].sceneBoundingRect()
        for card in cards[1:]:
            bounds = bounds.united(card.sceneBoundingRect())
        bounds = bounds.adjusted(-24, -54, 24, 22)
        super().__init__(0, 0, bounds.width(), bounds.height())
        self.setPos(bounds.topLeft())
        self.setZValue(-2)
        self.group, self.cards, self.board = group, cards, board
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Drag the header to move this assay")
        self.start = None

    def paint(self, painter, option, widget=None):
        painter.setBrush(QColor("#edf4ed"))
        painter.setPen(QPen(QColor("#80a293"), 1.5))
        painter.drawRoundedRect(self.rect(), 10, 10)
        painter.setPen(QColor("#184b38"))
        font = QFont("Sans Serif")
        font.setPixelSize(17)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(18, 7, self.rect().width() - 36, 31),
            Qt.AlignVCenter,
            self.group["format"] + " ELISA",
        )
        painter.setPen(QPen(QColor("#b3c9ba"), 1))
        painter.drawLine(QPointF(1, 40), QPointF(self.rect().right() - 1, 40))

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or event.pos().y() > 40:
            event.ignore()
            return
        self.start = event.scenePos()
        self.initial_pos = self.pos()
        self.origins = [c.pos() for c in self.cards]
        self.setCursor(Qt.ClosedHandCursor)
        event.accept()

    def mouseMoveEvent(self, event):
        if self.start is None:
            return
        offset = event.scenePos() - self.start
        self.setPos(self.initial_pos + offset)
        for card, pt in zip(self.cards, self.origins):
            card.setPos(pt + offset)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.start is None:
            return
        self.mouseMoveEvent(event)
        delta = self.pos() - self.initial_pos
        self.start = None
        self.setCursor(Qt.OpenHandCursor)
        if round(delta.x()) or round(delta.y()):
            self.board.group_moved.emit(
                self.group["id"], round(delta.x()), round(delta.y())
            )


def wire_path(a, b):
    """Route from the output's right edge to the input's left edge."""
    path = QPainterPath(a)
    if b.x() - a.x() >= 36:
        span = (b.x() - a.x()) / 2
        path.cubicTo(a + QPointF(span, 0), b - QPointF(span, 0), b)
    else:
        mid = (
            (a.y() + b.y()) / 2
            if abs(a.y() - b.y()) > H
            else max(a.y(), b.y()) + H / 2 + 18
        )
        for p in (
            a + QPointF(19, 0),
            QPointF(a.x() + 19, mid),
            QPointF(b.x() - 19, mid),
            b - QPointF(19, 0),
            b,
        ):
            path.lineTo(p)
    return path


class Arrow(QGraphicsPathItem):
    def __init__(self, source, target):
        super().__init__()
        self.source, self.target = source, target
        self.setPen(QPen(QColor("#30795f"), 2))
        self.setZValue(1)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.update_path()

    def update_path(self):
        self.setPath(
            wire_path(
                self.source.scenePos() + QPointF(6, 0),
                self.target.scenePos() - QPointF(7, 0),
            )
        )

    def boundingRect(self):
        return super().boundingRect().adjusted(-6, -6, 6, 6)

    def paint(self, painter, option, widget=None):
        super().paint(painter, option, widget)
        tip = self.path().currentPosition()
        painter.setBrush(QColor("#256a52"))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(
            QPolygonF([tip, tip + QPointF(-9, -5), tip + QPointF(-9, 5)])
        )


class Board(QGraphicsView):
    moved = Signal(str, int, int)
    picked = Signal(str)
    dropped = Signal(str, int, int)
    group_moved = Signal(str, int, int)
    linked = Signal(str, str)
    hint = Signal(str)

    def __init__(self):
        super().__init__()
        self.area = QGraphicsScene(self)
        self.setScene(self.area)
        self.cards = {}
        self.frames = {}
        self.incident = {}
        self.origin_port = None
        self.preview = None
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setBackgroundBrush(QColor("#f5f7f4"))
        self.setMinimumSize(230, 190)
        self.area.selectionChanged.connect(self.selection)

    def selection(self):
        items = self.area.selectedItems()
        if items and isinstance(items[0], Card):
            self.picked.emit(items[0].node["id"])

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        painter.setPen(QPen(QColor("#cbd7ce"), 1.5))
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
        self.origin_port = None
        self.preview = None
        self.incident = {}
        self.frames = {}
        self.cards = {}
        self.area.clear()
        members = {}
        for n in plan["nodes"]:
            card = Card(n, self)
            self.area.addItem(card)
            self.cards[n["id"]] = card
            if n.get("group"):
                members.setdefault(n["group"], []).append(card)
            if n["id"] == selected:
                card.setSelected(True)
        for group in plan.get("groups", []):
            cards = members.get(group["id"])
            if cards:
                frame = Frame(group, cards, self)
                self.area.addItem(frame)
                self.frames[group["id"]] = frame
        for a, b in plan["edges"]:
            if a in self.cards and b in self.cards:
                arrow = Arrow(self.cards[a].output, self.cards[b].input)
                self.area.addItem(arrow)
                for key in (a, b):
                    self.incident.setdefault(key, []).append(arrow)
        if not self.cards:
            text = self.area.addSimpleText(
                "Drag a standard assay or a step onto the board.",
                QFont("Sans Serif", 12),
            )
            text.setBrush(QColor("#42594e"))
            text.setPos(24, 38)
        self.area.setSceneRect(
            self.area.itemsBoundingRect()
            .adjusted(-20, -20, 36, 36)
            .united(QRectF(0, 0, 520, 330))
        )

    def update_wires(self, ident):
        for wire in self.incident.get(ident, []):
            wire.update_path()

    def mousePressEvent(self, event):
        port = self.itemAt(event.position().toPoint())
        if event.button() != Qt.LeftButton or not isinstance(port, Port):
            return super().mousePressEvent(event)
        self.origin_port = port
        self.preview = QGraphicsPathItem()
        self.preview.setPen(QPen(QColor("#26795f"), 2, Qt.DashLine))
        self.preview.setZValue(5)
        self.area.addItem(self.preview)
        event.accept()

    def mouseMoveEvent(self, event):
        if self.origin_port is None:
            return super().mouseMoveEvent(event)
        a = self.origin_port.scenePos()
        b = self.mapToScene(event.position().toPoint())
        self.preview.setPath(
            wire_path(a, b) if self.origin_port.output else wire_path(b, a)
        )
        event.accept()

    def cancel_wire(self):
        self.origin_port = None
        if self.preview:
            self.area.removeItem(self.preview)
            self.preview = None

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.origin_port:
            self.cancel_wire()
            return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.origin_port is None:
            return super().mouseReleaseEvent(event)
        origin = self.origin_port
        self.cancel_wire()
        end = self.itemAt(event.position().toPoint())
        if isinstance(end, Port) and end.output != origin.output:
            a, b = (origin, end) if origin.output else (end, origin)
            self.linked.emit(a.node_id, b.node_id)
        elif isinstance(end, Port):
            self.hint.emit("Connect an output circle to an input circle.")
        event.accept()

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
        key = bytes(event.mimeData().data("application/x-saki-block")).decode()
        if key in BLOCKS or (
            key.startswith(TEMPLATE_PREFIX) and key[len(TEMPLATE_PREFIX) :] in FORMATS
        ):
            pos = self.mapToScene(event.position().toPoint())
            self.dropped.emit(key, round(pos.x()), round(pos.y()))
            event.acceptProposedAction()
