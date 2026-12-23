"""Основа инструментов «картинка → картинка»: пачка, просмотр слева, настройки справа."""
import os
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QFileDialog

from . import store, toolwork
from .compare import CompareView, Strip, qimage
from .studio import FullPage, Invite, card, text
from .toolbox import ORIGIN, PHOTO
from .toolparts import painter
from .widgets import T, button
from .screenrec.tiles import Tile

PANEL = 316


def free_path(folder, stem, ext):
    """Не затирать готовое: «имя», «имя (2)» и так далее."""
    path, n = os.path.join(folder, f"{stem}.{ext}"), 2
    while os.path.exists(path):
        path, n = os.path.join(folder, f"{stem} ({n}).{ext}"), n + 1
    return path


class PicturePage(FullPage):
    many = True
    masks = "Картинки (%s);;Все файлы (*)" % " ".join("*" + e for e in PHOTO)
    invite_text = ("Брось сюда картинки", "")
    want, least = (1180, 780), (940, 660)

    def __init__(self, box):
        super().__init__(box)
        self.items, self.current = [], 0
        self.out_folder = ""
        self.note = ""
        self.invite = Invite(self, *self.invite_text, self.browse)
        self.view = CompareView(self)
        self.strip = Strip(self)
        self.strip.picked.connect(self.pick)
        self.strip.removed.connect(self.remove)
        self.strip.more.connect(self.browse)
        self.run_btn = button("", "go", self.run)
        self.stop_btn = button("Остановить", "soft", self.work.cancel)
        self.folder_btn = Tile("act", "", self.choose_folder, "folder")
        self.open_btn = Tile("act", "Показать", self.show_done, "probe")
        self.clear_btn = self.action_button("Очистить", self.clear)
        for item in (self.run_btn, self.stop_btn, self.folder_btn, self.open_btn):
            item.setParent(self)
        self.panel = QRect()
        self.zoom_btns = []
        for mark, tip, slot in (("minus", "Отдалить", lambda: self.view.zoom(1 / 1.5)),
                                ("plus", "Приблизить", lambda: self.view.zoom(1.5)),
                                ("fit", "Вся картинка", lambda: self.view.fit())):
            item = Tile("round", "", slot, mark)
            item.setParent(self)
            item.setToolTip(tip)
            item.setAccessibleName(tip)
            self.zoom_btns.append(item)
        self.controls_list = []  # виджеты панели настроек

    # --- файлы -----------------------------------------------------------------------
    def loaded(self):
        return bool(self.items)

    def status(self):
        if self.note:
            return self.note
        if not self.items:
            return "Всё считается на этом компьютере"
        done = sum(item["state"] == "done" for item in self.items)
        ready = f" · готово {done}" if done else ""
        return f"Картинок: {len(self.items)}{ready}"

    def item(self):
        return self.items[self.current] if self.items else None

    def read(self, path):
        """RGBA, а если прозрачности нет — обычная RGB."""
        picture = toolwork.load_picture(path)[0]
        if picture.getchannel("A").getextrema()[0] == 255:
            picture = picture.convert("RGB")
        return picture

    def setting(self, name, default):
        return self.box.host.settings.get(f"{self.key}_{name}", default)

    def remember(self, name, value):
        self.box.host.settings[f"{self.key}_{name}"] = value
        try:
            store.save_settings(self.box.host.settings)
        except OSError:
            pass

    def add(self, paths):
        if self.work.running:
            return
        self.note = ""
        fresh = []
        known = {item["path"] for item in self.items}
        for path in paths:
            if path in known:
                continue
            try:
                picture = self.read(path)
            except toolwork.Failed as problem:
                self.note = f"{os.path.basename(path)}: {problem}"
                continue
            thumb = picture.copy()
            thumb.thumbnail((160, 160))
            fresh.append({"path": path, "thumb": qimage(thumb), "size": picture.size,
                          "state": "", "out": ""})
        if fresh:
            at = len(self.items)
            self.items += fresh
            self.pick(at)
        self.show_state()

    def pick(self, index):
        self.current = max(0, min(len(self.items) - 1, index))
        item = self.item()
        if item:
            try:
                self.show_item(item)
            except toolwork.Failed as problem:
                self.note = str(problem)
        self.strip.set_items(self.items, self.current)
        self.changed()

    def show_item(self, item):
        self.view.set_images(qimage(self.read(item["path"])))

    def remove(self, index):
        if self.work.running:
            return
        del self.items[index]
        if not self.items:
            return self.clear()
        self.pick(min(self.current, len(self.items) - 1))
        self.show_state()

    def clear(self):
        if self.work.running:
            return
        self.items, self.current, self.note = [], 0, ""
        self.view.set_images(None)
        self.show_state()

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self.window(), "Куда сохранять",
                                                  self.out_folder or
                                                  self.box.host.settings.get("folder", ""))
        self.out_folder = folder
        self.arrange()

    def folder_label(self, short):
        folder = self.out_folder
        name = (os.path.basename(folder.rstrip("/\\")) or folder) if folder else ""
        self.folder_btn.setToolTip(folder or "Готовое кладётся рядом с оригиналом")
        if short:
            return name[:12] if name else "Куда класть"
        return "Папка: " + name[:22] if name else "Папка: рядом с оригиналом"

    def out_path(self, source, tail, ext):
        folder = self.out_folder or os.path.dirname(ORIGIN.get(source, source))
        if not os.access(folder, os.W_OK):
            folder = self.box.host.settings.get("folder") or os.path.expanduser("~")
        stem = os.path.splitext(os.path.basename(source))[0]
        return free_path(folder, f"{stem} {tail}", ext)

    def show_done(self):
        item = self.item()
        done = item["out"] if item and item["out"] else next(
            (i["out"] for i in self.items if i["out"]), "")
        if done:
            self.box.host.reveal_path(Path(done))

    # --- состояние и расстановка -----------------------------------------------------
    def show_state(self):
        full = bool(self.items)
        self.invite.setVisible(not full)
        for item in (self.view, self.strip, self.run_btn, self.folder_btn, *self.controls_list):
            item.setVisible(full)
        for item in self.zoom_btns:
            item.setVisible(full)
            item.raise_()
        self.stop_btn.setVisible(full and self.work.running)
        self.folder_btn.setVisible(full and not self.work.running)  # на его месте ход работы
        self.run_btn.setVisible(full and not self.work.running)
        self.open_btn.setVisible(full and any(i["out"] for i in self.items)
                                 and not self.work.running)
        self.clear_btn.setVisible(full and not self.work.running)
        for item in self.controls_list:
            item.setEnabled(not self.work.running)
        self.folder_btn.setEnabled(not self.work.running)
        if full:
            self.strip.set_items(self.items, self.current)
        self.arrange()
        self.update()

    def refresh(self):
        self.show_state()

    def changed(self):
        self.update()

    def layout_page(self, area):
        self.invite.setGeometry(area)
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        self.panel = QRect(x + w - PANEL, y, PANEL, h)
        left = w - PANEL - 12
        self.view.setGeometry(x, y, left, h - 72)
        self.strip.setGeometry(x, y + h - 64, left, 64)
        for i, item in enumerate(self.zoom_btns):
            item.setGeometry(x + left - 158 + i * 50, y + h - 72 - 56, 44, 44)
        px, pw = self.panel.x() + 14, PANEL - 28
        bottom = self.panel.bottom() - 13
        self.run_btn.setGeometry(px, bottom - 52, pw, 52)
        self.run_btn.setStyleSheet("min-height: 52px; max-height: 52px; border-radius: 26px; "
                                   "font-size: 15px;")
        self.stop_btn.setGeometry(px, bottom - 44, pw, 44)
        shown = not self.open_btn.isHidden()
        half = (pw - 8) // 2
        self.folder_btn.setText(self.folder_label(shown))
        self.folder_btn.setGeometry(px, bottom - 102, half if shown else pw, 44)
        self.open_btn.setGeometry(px + half + 8, bottom - 102, half, 44)
        foot = self.folder_btn.y() - 6
        self.layout_panel(QRect(px, self.panel.y() + 14, pw, foot - self.panel.y() - 14))

    def layout_panel(self, area):
        pass

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.items:
            return
        p = painter(self)
        card(p, self.panel, 22)
        self.paint_panel(p)
        if self.work.running:
            px, pw = self.stop_btn.x(), self.stop_btn.width()
            top = self.stop_btn.y() - 36
            p.setPen(Qt.NoPen)
            p.setBrush(self.palette_color("soft"))
            p.drawRoundedRect(px, top + 20, pw, 8, 4, 4)
            p.setBrush(self.palette_color("ac"))
            p.drawRoundedRect(px, top + 20, max(8, int(pw * self.work.share)), 8, 4, 4)
            text(p, QRect(px, top - 4, pw, 20), self.caption, 12, T["fg"], 700)

    def palette_color(self, key):
        from PySide6.QtGui import QColor
        return QColor(T[key])

    def heading_line(self, p, y, line):
        text(p, QRect(self.panel.x() + 16, y, PANEL - 32, 16), line, 10, T["mu"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)

    def paint_panel(self, p):
        pass

    # --- работа ----------------------------------------------------------------------
    caption = ""

    def run(self):
        pass

    def start_job(self, job, caption):
        self.caption, self.note = caption, ""
        self.work.start(job)
        self.show_state()
        self.box.busy.emit()

    def on_progress(self, share, caption):
        self.caption = f"{caption} · {share * 100:.0f}%"
        self.update()
        self.strip.set_items(self.items, self.current)

    def on_finished(self, result, error, stopped):
        for item in self.items:
            if item["state"] == "work":
                item["state"] = ""
        if stopped:
            self.note = "Остановлено"
        elif error:
            self.note = "Не получилось: " + error
            self.box.say(self.note)   # в шапке длинная причина не помещается
        self.finished_job(result, error, stopped)
        self.show_state()
        self.box.busy.emit()

    def finished_job(self, result, error, stopped):
        pass
