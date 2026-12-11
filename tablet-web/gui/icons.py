"""Small drink pictures drawn in code: a phin coffee filter, pandan leaves, red beans.

Each draws into a box of `size` logical pixels centred on (cx, cy).
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QPolygonF


def draw_icon(p, kind, cx, cy, size):
    """Draw the icon named by a menu entry's `icon` field."""
    draw = {"phin": _draw_phin, "leaf": _draw_pandan, "bean": _draw_beans}[kind]
    p.save()
    p.translate(cx, cy)
    p.scale(size / 32, size / 32)
    p.setPen(Qt.NoPen)
    draw(p)
    p.restore()


def _draw_phin(p):
    """A metal phin filter sitting on a glass of coffee with condensed milk at the bottom."""
    glass = QPolygonF([QPointF(-9, -2), QPointF(9, -2), QPointF(7, 15), QPointF(-7, 15)])
    p.setBrush(QColor(255, 255, 255, 40))
    p.drawPolygon(glass)
    p.setBrush(QColor("#4A2A18"))
    p.drawPolygon(QPolygonF([QPointF(-8.4, 3), QPointF(8.4, 3), QPointF(7.4, 11), QPointF(-7.4, 11)]))
    p.setBrush(QColor("#F3E2C0"))
    p.drawPolygon(QPolygonF([QPointF(-7.4, 11), QPointF(7.4, 11), QPointF(7, 15), QPointF(-7, 15)]))
    p.setPen(QPen(QColor(255, 255, 255, 170), 1.1))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(glass)

    metal = QLinearGradient(-10, 0, 10, 0)
    metal.setColorAt(0, QColor("#9EA3AA"))
    metal.setColorAt(0.45, QColor("#F2F3F5"))
    metal.setColorAt(1, QColor("#8A8F96"))
    p.setPen(Qt.NoPen)
    p.setBrush(metal)
    p.drawRoundedRect(QRectF(-12, -4, 24, 2.6), 1, 1)
    p.drawRect(QRectF(-7, -13, 14, 9.5))
    p.drawRoundedRect(QRectF(-8, -15, 16, 2.6), 1, 1)
    p.drawEllipse(QPointF(0, -16.5), 2, 1.6)
    p.setBrush(QColor("#4A2A18"))
    p.drawEllipse(QPointF(0, 0.5), 1.1, 1.6)


def _draw_pandan(p):
    """Three long pandan blades fanning up from one point."""
    for angle, length, shade in ((-28, 30, "#2E7D45"), (24, 28, "#3A9152"), (-4, 33, "#4FAE63")):
        p.save()
        p.translate(0, 15)
        p.rotate(angle)
        blade = QPainterPath(QPointF(0, 0))
        blade.cubicTo(QPointF(-5.5, -length * 0.35), QPointF(-3.5, -length * 0.8), QPointF(0, -length))
        blade.cubicTo(QPointF(3.5, -length * 0.8), QPointF(5.5, -length * 0.35), QPointF(0, 0))
        p.setBrush(QColor(shade))
        p.drawPath(blade)
        p.setPen(QPen(QColor(255, 255, 255, 90), 0.8))
        p.drawLine(QPointF(0, -2), QPointF(0, -length + 3))
        p.setPen(Qt.NoPen)
        p.restore()


def _draw_beans(p):
    """Three red beans, each with a small white eye."""
    for x, y, angle in ((-6.5, 4, -25), (6, 5, 20), (0, -6, 0)):
        p.save()
        p.translate(x, y)
        p.rotate(angle)
        p.setBrush(QColor("#8E1F26"))
        p.drawEllipse(QPointF(0, 0), 7.5, 5.4)
        p.setBrush(QColor(255, 255, 255, 60))
        p.drawEllipse(QPointF(-2.5, -1.8), 2.6, 1.4)
        p.setBrush(QColor("#F5EBDD"))
        p.drawRoundedRect(QRectF(-2.2, 3.4, 4.4, 1.3), 0.6, 0.6)
        p.restore()
