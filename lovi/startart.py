"""Картинка стартовых экранов Загрузчика, Конвертера и Компрессора: стеклянная пара плиток.

Задняя плитка — чистый акцент без значка: под матовым стеклом не должно быть рисунка,
иначе он мутит значок на передней."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

from .smart import bolt
from .toolparts import draw_icon
from .widgets import T

KINDS = ("loader", "convert", "compress")
TILE, ROUND = 82.0, 22.0


def tile():
    path = QPainterPath()
    path.addRoundedRect(QRectF(-TILE / 2, -TILE / 2, TILE, TILE), ROUND, ROUND)
    return path


def back_brush():
    accent = QColor(T["ac"])
    fill = QLinearGradient(-TILE / 2, -TILE / 2, TILE / 2, TILE / 2)
    fill.setColorAt(0, accent.lighter(118))
    fill.setColorAt(1, accent.darker(128))
    return fill


def paint_pair(p, center, form, scale=1.0, spread=0.0, lift=0.0, charge=0.0, opacity=1.0):
    """form: 0 загрузчик, 1 конвертер, 2 компрессор (дробное — по пути между ними).
    spread 0..1 — плитки расходятся (тащат файл), lift — покачивание, charge — молния."""
    if scale <= .02 or opacity <= 0:
        return
    dark = QColor(T["bg"]).lightness() < 128
    shape = tile()
    p.save()
    p.setOpacity(opacity)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(center)
    p.scale(scale * 1.15, scale * 1.15)

    p.save()  # задняя плитка
    p.translate(-18 - 10 * spread, -10 - 3 * lift)
    p.rotate(-10 - 10 * spread)
    p.fillPath(shape, back_brush())
    if charge > .02:  # умный режим: молния в свободном от стекла углу
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["on"]))
        p.drawPath(bolt(-20, -18, 26 * charge))
    p.restore()
    back = p.transform()

    p.translate(18 + 8 * spread, 10 + 3 * lift)
    p.rotate(7 + 7 * spread)
    p.setPen(Qt.NoPen)
    for grow, alpha in ((5, 14), (2.5, 22)):  # тень
        p.setBrush(QColor(0, 0, 0, alpha if dark else alpha // 2))
        p.drawRoundedRect(QRectF(-TILE / 2 - grow, -TILE / 2 - grow + 7, TILE + 2 * grow, TILE + 2 * grow),
                          ROUND + grow, ROUND + grow)
    # стекло непрозрачное: фон окна, а сквозь него — только мягкий отсвет задней плитки
    p.fillPath(shape, QColor(T["card"]))
    p.save()
    p.setClipPath(shape)
    front = p.transform()
    p.setTransform(back)
    p.translate(-18 - 10 * spread, -10 - 3 * lift)
    p.rotate(-10 - 10 * spread)
    glow = QColor(T["ac"])
    glow.setAlpha(62)
    p.setBrush(glow)
    for grow in (0, 4, 8):
        glow.setAlpha(34 - grow * 2)
        p.setBrush(glow)
        p.drawRoundedRect(QRectF(-TILE / 2 - grow, -TILE / 2 - grow, TILE + 2 * grow, TILE + 2 * grow),
                          ROUND + grow, ROUND + grow)
    p.setTransform(front)
    p.restore()
    sheen = QLinearGradient(0, -TILE / 2, 0, TILE / 2)
    sheen.setColorAt(0, QColor(255, 255, 255, 30 if dark else 210))
    sheen.setColorAt(1, QColor(255, 255, 255, 8 if dark else 110))
    p.fillPath(shape, sheen)
    rim = QLinearGradient(0, -TILE / 2, 0, TILE / 2)
    rim.setColorAt(0, QColor(255, 255, 255, 80 if dark else 255))
    rim.setColorAt(1, QColor(255, 255, 255, 24 if dark else 150))
    p.setPen(QPen(rim, 1.2))
    p.setBrush(Qt.NoBrush)
    p.drawPath(shape)
    for index, kind in enumerate(KINDS):
        near = 1 - abs(form - index)
        if near > .05:
            color = QColor(T["fg"])
            color.setAlphaF(min(near, 1.0))
            p.save()
            p.rotate((1 - near) * -110)
            draw_icon(p, kind, QPointF(0, 0), 38 * min(near, 1.15), color, 1.7)
            p.restore()
    p.restore()
