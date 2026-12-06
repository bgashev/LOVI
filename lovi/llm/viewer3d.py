"""Окно просмотра 3D-объекта: вращать мышью, приближать колесом, сохранить и доработать.

Рисуется программно (numpy + QPainter): ни OpenGL, ни видеокарта не нужны, окно открывается
везде одинаково."""
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QVBoxLayout, QWidget)

from ..parts import font
from ..widgets import T
from . import lens, mesh3d

LIGHT = np.array([-.45, .8, .55])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
MOST_FACES = 9000      # больше не рисуем: выбираем часть, вид остаётся плавным


class Stage(QWidget):
    """Сам объект на мягком «столе»."""
    changed = Signal()

    def __init__(self, mesh):
        super().__init__()
        self.setMinimumSize(420, 340)
        self.setCursor(Qt.OpenHandCursor)
        self.yaw, self.pitch, self.zoom = .6, -.35, 1.0
        self.speed, self.last, self.press = .35, time.monotonic(), None
        self.wire, self.hold_until = False, 0.0
        self.set_mesh(mesh)
        self.tick = QTimer(self)
        self.tick.setInterval(16)
        self.tick.timeout.connect(self.step)

    def set_mesh(self, mesh):
        self.mesh = mesh
        keep = np.arange(len(mesh.faces))
        if len(keep) > MOST_FACES:
            keep = keep[np.linspace(0, len(keep) - 1, MOST_FACES).astype(int)]
        self.shown = keep
        centre = (mesh.verts.max(axis=0) + mesh.verts.min(axis=0)) / 2
        self.centre = centre
        self.radius = float(np.linalg.norm(mesh.verts - centre, axis=1).max()) or 1.0
        self.update()

    def showEvent(self, event):
        self.last = time.monotonic()
        self.tick.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.tick.stop()
        super().hideEvent(event)

    def step(self):
        now = time.monotonic()
        passed, self.last = min(.05, now - self.last), now
        if self.press is None and now > self.hold_until:
            self.yaw += self.speed * passed
        self.update()

    def mousePressEvent(self, event):
        self.press = event.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.press is None:
            return
        delta = event.position() - self.press
        self.press = event.position()
        self.yaw += delta.x() * .011
        self.pitch = max(-1.45, min(1.45, self.pitch + delta.y() * .009))

    def mouseReleaseEvent(self, _):
        self.press = None
        self.hold_until = time.monotonic() + 2.5   # после поворота рукой вращение ждёт
        self.setCursor(Qt.OpenHandCursor)

    def wheelEvent(self, event):
        self.zoom = max(.4, min(4.0, self.zoom * (1.0015 ** event.angleDelta().y())))
        event.accept()

    def mouseDoubleClickEvent(self, _):
        self.yaw, self.pitch, self.zoom = .6, -.35, 1.0

    def project(self):
        """Вершины после поворота: (x, y на экране, глубина)."""
        v = (self.mesh.verts - self.centre) / self.radius
        cy, sy, cx, sx = math.cos(self.yaw), math.sin(self.yaw), math.cos(self.pitch), math.sin(self.pitch)
        x = v[:, 0] * cy + v[:, 2] * sy
        z = v[:, 2] * cy - v[:, 0] * sy
        y = v[:, 1] * cx - z * sx
        z = z * cx + v[:, 1] * sx
        return x, -y, z

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect())
        night = QColor(T["bg"]).lightness() < 128
        base = QColor(T["bg"])
        p.fillRect(box, base)
        scale = min(box.width(), box.height()) * .36 * self.zoom
        centre = QPointF(box.center().x(), box.center().y() + box.height() * .02)
        # тёплое свечение и мягкий «стол» под объектом
        glow = QRadialGradient(centre + QPointF(0, scale * .7), scale * 2.0)
        glow.setColorAt(0, QColor(255, 92, 57, 70 if night else 62))
        glow.setColorAt(1, QColor(255, 92, 57, 0))
        p.fillRect(box, glow)
        x, y, z = self.project()
        low = centre.y() + float(y.max()) * scale + 14      # тень лежит прямо под объектом
        floor = QRectF(centre.x() - scale * .95, low - scale * .1, scale * 1.9, scale * .2)
        shadow = QRadialGradient(floor.center(), scale * .95)
        shadow.setColorAt(0, QColor(0, 0, 0, 80 if night else 55))
        shadow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(shadow)
        p.drawEllipse(floor)
        faces = self.mesh.faces[self.shown]
        tri = np.stack([x[faces], y[faces]], axis=2)           # F×3×2
        depth = z[faces].mean(axis=1)
        a, b, c = (np.column_stack([x[faces[:, i]], y[faces[:, i]], z[faces[:, i]]]) for i in range(3))
        normal = np.cross(b - a, c - a)
        length = np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
        normal = normal / length
        facing = normal[:, 2]                                   # < 0 — лицом к нам (z к зрителю меньше)
        light = np.array([LIGHT[0], -LIGHT[1], -LIGHT[2]])
        shade = np.clip(np.abs(normal @ light) * .75 + .25, 0, 1)
        order = np.argsort(-depth)                              # дальние первыми
        paint = QPen(Qt.NoPen)
        warm = np.array([255, 236, 224]) if not night else np.array([232, 222, 214])
        for i in order:
            pts = tri[i] * scale
            poly = QPolygonF([QPointF(centre.x() + pts[k][0], centre.y() + pts[k][1])
                              for k in range(3)])
            s = shade[i] * (1.0 if facing[i] < 0 else .82)
            colour = QColor(*(int(max(0, min(255, ch * s))) for ch in warm))
            if self.wire:
                p.setPen(QPen(QColor(T["fg"]), .6))
                p.setBrush(Qt.NoBrush if facing[i] > 0 else colour)
            else:
                p.setPen(QPen(colour, .6))   # кромка того же цвета: швов между гранями нет
                p.setBrush(colour)
            p.drawPolygon(poly)
        p.setPen(paint)
        p.end()


class Viewer(QWidget):
    """Окно: заголовок, сцена, кнопки «Сохранить как», «Доработать»."""
    closed = Signal()

    def __init__(self, mesh, title="3D-объект", path=None, parent=None):
        super().__init__(parent, Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.mesh, self.title, self.path, self.drag = mesh, title, path, None
        self.history = []
        self.resize(760, 620)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QWidget()
        self.card.setObjectName("card3d")
        outer.addWidget(self.card)
        column = QVBoxLayout(self.card)
        column.setContentsMargins(18, 14, 18, 16)
        column.setSpacing(10)
        top = QHBoxLayout()
        self.head = QLabel(title)
        self.head.setStyleSheet(f"color:{T['fg']};background:transparent;font-size:16px;"
                                "font-weight:700;")
        top.addWidget(self.head)
        top.addStretch()
        self.info = QLabel("")
        self.info.setStyleSheet(f"color:{T['mu']};background:transparent;font-size:12px;")
        top.addWidget(self.info)
        top.addWidget(lens.Round("close", "Закрыть", self.close, 34))
        column.addLayout(top)
        self.stage = Stage(mesh)
        column.addWidget(self.stage, 1)
        hint = QLabel("Тяни — вращать · колесо — приблизить · двойной щелчок — сбросить вид")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(f"color:{T['mu']};background:transparent;font-size:11px;")
        column.addWidget(hint)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.wire_btn = lens.Capsule("Сетка", self.toggle_wire, "", height=34)
        self.smooth_btn = lens.Capsule("Сгладить", self.smooth, "", height=34)
        self.size_btn = lens.Capsule("Размер для печати…", self.resize_print, "", height=34)
        self.undo_btn = lens.Capsule("Отменить правку", self.undo, "bare", height=34)
        for item in (self.wire_btn, self.smooth_btn, self.size_btn, self.undo_btn):
            row.addWidget(item)
        row.addStretch()
        self.folder_btn = lens.Capsule("В папке", self.show_folder, "bare", height=34)
        self.save_btn = lens.Capsule("Сохранить как…", self.export, "ink", height=36, wide=150)
        row.addWidget(self.folder_btn)
        row.addWidget(self.save_btn)
        column.addLayout(row)
        self.refresh()

    # --- вид ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(lens.tint("fg", .16), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(box, 26, 26)
        p.end()

    def refresh(self):
        w, h, d = self.mesh.size()
        self.info.setText(f"{len(self.mesh.faces):,} граней · {w:.1f}×{h:.1f}×{d:.1f}".replace(",", " "))
        self.undo_btn.setVisible(bool(self.history))
        self.folder_btn.setVisible(bool(self.path))
        self.stage.set_mesh(self.mesh)

    def toggle_wire(self):
        self.stage.wire = not self.stage.wire
        self.wire_btn.setText("Заливка" if self.stage.wire else "Сетка")

    # --- доработка ---
    def edit(self, mesh):
        self.history.append(self.mesh)
        self.mesh = mesh
        self.refresh()

    def smooth(self):
        self.edit(self.mesh.smooth(rounds=2, amount=.5))

    def resize_print(self):
        mm, ok = QInputDialog.getInt(self, "Размер для печати", "Самая большая сторона, мм:",
                                     100, 5, 2000)
        if ok:
            self.edit(self.mesh.scaled_to(mm))

    def undo(self):
        if self.history:
            self.mesh = self.history.pop()
            self.refresh()

    # --- сохранить ---
    def export(self):
        stem = (self.path and Path(self.path).stem) or "объект"
        start = str(Path(self.path).with_name(stem)) if self.path else stem
        name, kind = QFileDialog.getSaveFileName(
            self, "Сохранить 3D-объект", start,
            "GLB — для сайтов, Blender и AR (*.glb);;OBJ — универсальный (*.obj);;"
            "STL — для 3D-печати (*.stl)")
        if not name:
            return
        suffix = {"GLB": ".glb", "OBJ": ".obj", "STL": ".stl"}.get(kind[:3], ".glb")
        if Path(name).suffix.lower() not in mesh3d.WRITERS:
            name += suffix
        try:
            self.path = str(mesh3d.save(self.mesh, name))
        except OSError as error:
            self.info.setText(f"Не сохранилось: {error}")
            return
        self.info.setText("Сохранено ✓ " + Path(self.path).name)
        self.folder_btn.setVisible(True)

    def show_folder(self):
        if not self.path:
            return
        folder = str(Path(self.path).parent)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(Path(self.path))])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", self.path])
        else:
            subprocess.Popen(["xdg-open", folder])

    # --- окно без рамки: тащить за верх, закрыть Esc ---
    def mousePressEvent(self, event):
        if event.position().y() < 56:
            self.drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.move(event.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, _):
        self.drag = None

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.close()
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)
