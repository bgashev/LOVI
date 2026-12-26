"""Общее для окна входа и настроек: кружок с аватаркой, карточка-пропуск, поля."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QFont, QColor, QConicalGradient, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QLineEdit

from .. import typeface
from ..widgets import T, button
from . import session

_cache = (None, None)


def picture():
    """Своя аватарка или None."""
    global _cache
    path = session.picture_path()
    try:
        stamp = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return None
    if _cache[0] != stamp:
        pix = QPixmap.fromImage(QImage(str(path)))
        _cache = (stamp, None if pix.isNull() else pix)
    return _cache[1]


def paint_face(p, rect: QRectF, name: str, pix=None, back=None, ink="#FFFFFF"):
    """Аватарка кружком, а без неё первая буква имени."""
    circle = QPainterPath()
    circle.addEllipse(rect)
    p.save()
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    if pix is not None:
        p.setClipPath(circle, Qt.IntersectClip)
        p.drawPixmap(rect, pix, QRectF(pix.rect()))
    else:
        p.fillPath(circle, back if back is not None else QColor(255, 255, 255, 52))
        p.setFont(typeface.display(max(10, int(rect.height() * .4)), QFont.Black))
        p.setPen(QColor(ink))
        p.drawText(rect, Qt.AlignCenter, (name.strip()[:1] or "L").upper())
    p.restore()


def card_shade(tone: QColor, light: float) -> QColor:
    """Оттенок акцента заданной светлоты, на котором читается белый текст."""
    hue, rich = max(0.0, tone.hslHueF()), tone.hslSaturationF()
    if tone.hsvSaturationF() < .2:  # белый, чёрный и серый акцент: тёплый графит
        hue, rich = .09, .06
    color = QColor.fromHslF(hue, rich, light)
    while .299 * color.redF() + .587 * color.greenF() + .114 * color.blueF() > .56:
        color = color.darker(108)
    return color


def pastel(tone, share):
    """Акцент, разведённый в цвете карточки: share 0 — карточка, 1 — сам акцент."""
    base, tone = QColor(T["card"]), QColor(tone)
    return QColor(*(round(a + (b - a) * share) for a, b in
                    ((base.red(), tone.red()), (base.green(), tone.green()), (base.blue(), tone.blue()))))


def card_fill(rect: QRectF) -> QLinearGradient:
    """Пропуск: мягкая пастель в цвет акцента, светлее у фото и тише к правому краю."""
    dark = QColor(T["bg"]).lightness() < 128
    fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
    for at, share in ((0, .25 if dark else .30), (.6, .14 if dark else .17), (1, .07 if dark else .09)):
        fill.setColorAt(at, pastel(T["ac"], share))
    return fill


def card_glow(rect: QRectF) -> QRadialGradient:
    """Тихое свечение акцента за аватаркой."""
    glow = QRadialGradient(QPointF(rect.x() + 52, rect.y() + 52), 150)
    tone = QColor(T["ac"])
    tone.setAlpha(70)
    glow.setColorAt(0, tone)
    tone.setAlpha(0)
    glow.setColorAt(1, tone)
    return glow


def paint_shine(p, rect: QRectF, radius: float):
    """Медленный блик по кругу."""
    angle = -(time.monotonic() % 7) / 7 * 360
    sweep = QConicalGradient(rect.center(), angle)
    clear, light = QColor(255, 255, 255, 0), QColor(255, 255, 255, 62)
    for at, color in ((0, clear), (.40, clear), (.48, light), (.56, clear), (1, clear)):
        sweep.setColorAt(at, color)
    shape = QPainterPath()
    shape.addRoundedRect(rect, radius, radius)
    p.fillPath(shape, sweep)


def paint_check(p, center: QPointF, radius: float):
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(center, radius, radius)
    p.setPen(QPen(QColor(T["ac"]), radius * .17, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    k = radius / 31
    path = QPainterPath(center + QPointF(-13 * k, 1 * k))
    path.lineTo(center + QPointF(-4 * k, 10 * k))
    path.lineTo(center + QPointF(14 * k, -9 * k))
    p.drawPath(path)
    p.restore()


def field(placeholder, secret=False, limit=120) -> QLineEdit:
    item = QLineEdit()
    item.setObjectName("idfield")
    item.setPlaceholderText(placeholder)
    item.setAccessibleName(placeholder)
    item.setMaxLength(limit)
    if secret:
        item.setEchoMode(QLineEdit.Password)
    item.setFixedHeight(44)
    return item


def ink(text, slot=None):
    """Тёмная капсула «Чернила» — главное действие."""
    item = button(text, "ink", slot)
    return item


def link(text, slot=None):
    item = button(text, "idlink", slot)
    return item


def sheet() -> str:
    """Стили полей и капсул LOVI ID; зовётся заново при смене темы."""
    return f"""
QLineEdit#idfield {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 16px; padding: 0 16px; font-size: 14px; }}
QLineEdit#idfield:focus {{ border: 1px solid {T['ac']}; }}
QPushButton#ink {{ background: {T['fg']}; color: {T['bg']}; border: none; min-height: 40px; max-height: 40px; border-radius: 20px; padding: 0 24px; font-weight: 800; font-size: 14px; }}
QPushButton#ink:hover {{ background: {T['ac']}; color: #FFFFFF; }}
QPushButton#ink:disabled {{ background: {T['soft']}; color: {T['mu']}; }}
QPushButton#idlink {{ background: transparent; color: {T['mu']}; font-size: 12px; font-weight: 700; padding: 4px 6px; }}
QPushButton#idlink:hover {{ color: {T['ac']}; background: transparent; }}
QPushButton#glass {{ background: {T['card']}; color: {T['fg']}; border: 1px solid {T['line']}; border-radius: 16px; padding: 0 14px; min-height: 30px; font-size: 12px; font-weight: 700; }}
QPushButton#glass:hover {{ border: 1px solid {T['ac']}; color: {T['ac']}; background: {T['card']}; }}
"""
