"""Ход скана: снимки телефона и файлы → страницы, вид страниц → живой предпросмотр.

Связь, живые кадры и потоки общие со сканером нот (omr/session.py); здесь то, что касается документов."""
import io
import os
import queue
import re
import shutil
import tempfile
import threading
import time

import numpy as np
from PIL import Image, ImageOps

from .. import store, toolwork
from ..omr import leaf, paper
from ..omr import session as base
from . import eye, flat, ink

LOW, HIGH, TILE = 1000, 2300, 260        # предпросмотр: пока тянут ползунок, когда отпустили, плитка вида
PHONE = {"Сканер нот": "Сканер", "<h1>Сканер нот</h1>": "<h1>Сканер</h1>",
         "Наведи на ноты": "Наведи на лист", "Не вижу нотных линеек": "Не вижу листа", "Нужен весь лист в кадре": "Нужен весь лист в кадре",
         "Положи ноты на стол и наведи телефон.": "Положи лист на стол и наведи телефон.",
         "Ноты на компьютере": "Готово", "Собираю партитуру. Телефон можно убрать.": "Страницы на компьютере. Телефон можно убрать."}
ART = ('<g class="n"><rect x="44" y="38" width="26" height="26" rx="8" fill="__AC__" stroke="none"/></g>'
       '<g stroke="currentColor" stroke-width="4"><g class="n" style="animation-delay:.1s"><path d="M82 46h52"/></g>'
       '<g class="n" style="animation-delay:.2s"><path d="M82 57h34"/></g>'
       + "".join(f'<g class="n" style="animation-delay:{.4 + n * .25:.2f}s"><path d="M46 {84 + n * 13}h{98 if n % 3 < 2 else 60}"/></g>'
                 for n in range(5)) + "</g>"
       '<g class="n" style="animation-delay:1.7s" stroke-width="2"><rect x="46" y="152" width="44" height="34" rx="6"/>'
       '<path d="M50 180l12-14 9 9 6-5 9 10"/></g><g class="n" style="animation-delay:1.8s" stroke="__AC__" stroke-width="2.6">'
       '<path d="M104 178c8-20 12-20 12-6s6 8 10-2 6 8 16 2"/></g>')


def phone_words(html):
    """Общая страница камеры говорит о документах."""
    page = html.decode("utf-8")
    page = re.sub(r"<!--art-->.*?<!--/art-->", lambda _: ART, page, flags=re.S)
    for old, new in PHONE.items():
        page = page.replace(old, new)
    return page.encode("utf-8")


class Page:
    """Лист: исходный снимок и расправленная страница на диске, вид — числами, на экране — предпросмотр."""

    def __init__(self, home, image, quad=None, name="", look=None):
        base.Page.top += 1
        self.id, self.name = base.Page.top, name
        self.home, self.stamp, self.turns = home, 0, 0
        self.look = look or ink.Look()
        self.state, self.share, self.caption, self.error = "done", 1.0, "", ""
        self.spots, self.doubts, self.result = [], [], None
        self.stop, self.lock = threading.Event(), threading.Lock()
        self.raw = os.path.join(home, f"{self.id}-raw.jpg")
        self.flat = os.path.join(home, f"{self.id}-flat.jpg")
        self.wide = self.before = self.was = None       # QImage: сейчас, снимок без обработки, прошлый вид
        self.tiles, self.drawn, self.changed_at = {}, None, 0.0
        image = image.convert("RGB")
        if max(image.size) > 4600:
            image.thumbnail((4600, 4600), Image.LANCZOS)
        image.save(self.raw, "JPEG", quality=94, subsampling=0)
        self.size = image.size
        self.lay(image, quad, own=False)

    def lay(self, image, quad, own):
        """Расправить лист заново: по найденным углам или по рамке человека."""
        made, self.quad = flat.sheet(image, quad if own else None)
        if self.quad is None and quad is not None and not own:      # на снимке край не нашёлся — берём из живого кадра
            made, self.quad = flat.straighten(image, quad), np.asarray(quad, float)
        if not own and flat.sideways(made):
            self.turns = (self.turns + 1) % 4
        self.settle(made)

    def settle(self, made):
        if self.turns:
            made = made.transpose({1: Image.ROTATE_270, 2: Image.ROTATE_180, 3: Image.ROTATE_90}[self.turns])
        made.save(self.flat, "JPEG", quality=95, subsampling=0)
        with self.lock:
            self.sheets = {}
            small = made.copy()
            small.thumbnail((LOW, LOW), Image.LANCZOS)
            self.sheets[LOW] = ink.prepare(small)
            tile = made.copy()
            tile.thumbnail((TILE, TILE), Image.LANCZOS)
            self.sheets[TILE] = ink.prepare(tile)
        self.before = base.picture(small)
        grey = paper.grey(made, 1100)
        self.face, sharp = eye.face(grey), eye.sharpness(grey)
        self.soft = sharp is not None and sharp < .30
        dark = float(np.percentile(grey, 90)) < 70
        self.spots = [(0, 0, 1, 1, "темно" if dark else "мутно")] if dark or self.soft else []
        self.tiles = {view: base.picture(ink.finish(self.sheets[TILE], ink.Look(dust=False).turned(view))) for view, _ in ink.VIEWS}
        self.wide = base.picture(ink.finish(self.sheets[LOW], self.look))
        self.drawn = self.look, LOW
        self.was = self.before
        self.changed_at = time.monotonic()
        self.stamp += 1

    def paint(self, side):
        """Предпросмотр нужной чёткости для нынешнего вида."""
        look = self.look
        if side not in self.sheets:
            with Image.open(self.flat) as source:
                big = source.convert("RGB")
            big.thumbnail((side, side), Image.LANCZOS)
            sheet = ink.prepare(big)
            with self.lock:
                self.sheets[side] = sheet
        made = base.picture(ink.finish(self.sheets[side], look))
        if self.drawn and self.drawn[0].view != look.view:
            self.was, self.changed_at = self.wide, time.monotonic()
        self.wide, self.drawn = made, (look, side)
        self.stamp += 1

    def rest(self):
        """Лист больше не на экране: крупная копия памяти не стоит."""
        with self.lock:
            self.sheets.pop(HIGH, None)

    def card(self, side=360):
        with Image.open(self.flat) as source:
            small = source.convert("RGB")
        small.thumbnail((side, side), Image.LANCZOS)
        out = io.BytesIO()
        ink.finish(ink.prepare(small), self.look.moved("dust", False)).convert("RGB").save(out, "JPEG", quality=72)
        import base64
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()

    def foggy(self, _):
        return False


class Session(base.Session):
    EYE, ROAD = eye.Watcher, "scan"
    words = staticmethod(phone_words)

    def __init__(self):
        root = store.data_dir() / "scan"
        root.mkdir(parents=True, exist_ok=True)
        for old in root.iterdir():              # прошлый запуск мог не прибрать за собой
            if old.is_dir() and time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        self.home = tempfile.mkdtemp(prefix="s", dir=root)
        self.look, self.together = ink.Look(), True      # вид новых листов; менять сразу все
        self.coming = 0                         # листы, которые ещё расправляются
        self.want, self.wake = None, threading.Event()   # (лист, сторона) — что перерисовать
        self.blurs = self.misses = 0
        super().__init__()

    # --- новые листы -----------------------------------------------------------------
    def add(self, image, quad=None, name=""):
        self.coming += 1
        self.changed.emit()
        try:
            return Page(self.home, image, quad, name, self.look)
        finally:
            self.coming -= 1

    def take(self, image):
        by_hand, self.by_hand = self.by_hand, False
        quad = self.live_quad()
        if not by_hand and leaf.look(image)["quad"] is None and (quad is None or self.misses < 2):
            self.misses += 1            # листа на снимке нет: стол и стену в скан не берём
            self.watcher.rearm()
            return self.tell({"t": "again", "hint": "music" if quad is None else "hold"})
        self.misses = 0
        page = self.add(image, None if quad is None else quad.copy())
        page.shot, page.corners = base.shot_of(image, page.quad)
        if page.soft and not by_hand and self.blurs < 2:        # рука дрогнула: снимаем ещё, человек и не заметит
            self.blurs += 1
            self.watcher.rearm()
            self.changed.emit()
            return self.tell({"t": "again", "hint": "blur"})
        self.blurs = 0
        same = next((p for p in self.pages if eye.alike(page.face, p.face) > eye.SAME), None)
        if same is not None and not by_hand:            # этот лист уже есть: второй раз его не кладём
            self.forget(page)
            self.watcher.taken([p.face for p in self.pages])
            self.changed.emit()
            return self.tell({"t": "again", "hint": "next"})
        if same is not None:
            page.look, page.id = same.look, same.id             # тот же лист: новый снимок встаёт на место старого
            self.pages[self.pages.index(same)] = page
        else:
            self.pages.append(page)
        self.watcher.taken([p.face for p in self.pages])
        self.tell({"t": "page", "n": len(self.pages), "img": page.card()})
        self.ask_paint(page, LOW)
        self.landed.emit(page)
        self.changed.emit()

    def bring(self, paths):
        """Картинки и PDF — тем же путём, что и снимки."""
        def work():
            for path in paths:
                name = os.path.basename(str(path))
                try:
                    for image in base.sheets(path):
                        page = self.add(image, name=name)
                        self.pages.append(page)
                        self.landed.emit(page)
                        self.changed.emit()
                except toolwork.Failed as problem:
                    self.said.emit(f"{name}: {problem}")
                except Exception:
                    self.said.emit(f"{name}: не открылось")
            self.changed.emit()
        threading.Thread(target=work, daemon=True).start()

    # --- вид -------------------------------------------------------------------------
    def restyle(self, page, look, final=True):
        """Новый вид листа (или всех сразу)."""
        page.look = look
        if self.together:
            self.look = look
            for other in self.pages:
                other.look = look
        self.ask_paint(page, HIGH if final else LOW)

    def ask_paint(self, page, side):
        self.want = page, side
        self.wake.set()

    def read(self):
        """Поток предпросмотра: рисуем только последнее, что попросили, остальные листы — когда свободны."""
        while not self.closed.is_set():
            if not self.wake.wait(.3):
                late = next((p for p in list(self.pages) if p.drawn and p.drawn[0] != p.look), None)
                if late is not None:
                    self.paint(late, LOW)
                continue
            self.wake.clear()
            want, self.want = self.want, None
            if want:
                page, side = want
                if side != LOW and page.drawn and page.drawn[0] != page.look:
                    self.paint(page, LOW)           # сразу показываем новый вид, чёткость придёт следом
                    if self.wake.is_set():
                        continue
                self.paint(page, side)

    def paint(self, page, side):
        try:
            page.paint(side)
        except Exception as problem:
            page.state, page.error = "fail", str(problem)[:100] or "не получилось"
        self.changed.emit()

    # --- правки листа ------------------------------------------------------------------
    def redo_page(self, page, change):
        """Повернуть или взять другую рамку: счёт в потоке, лист на это время ждёт."""
        page.state = "wait"
        self.changed.emit()

        def work():
            try:
                with Image.open(page.raw) as source:
                    image = ImageOps.exif_transpose(source).convert("RGB")
                change(image)
                page.state = "done"
                self.ask_paint(page, HIGH)
            except Exception as problem:
                page.state, page.error = "fail", str(problem)[:100] or "не получилось"
            self.changed.emit()
        threading.Thread(target=work, daemon=True).start()

    def turn(self, page):
        def change(image):
            page.turns = (page.turns + 1) % 4
            with Image.open(page.flat) as now:
                made = now.convert("RGB").transpose(Image.ROTATE_270)
            keep, page.turns = page.turns, 0        # на диске лист уже повёрнут
            page.settle(made)
            page.turns = keep
        self.redo_page(page, change)

    def frame(self, page, quad):
        """Рамка руками; None — найти снова самим, «whole» — весь снимок."""
        def change(image):
            page.turns = 0
            if quad is None:
                return page.lay(image, None, own=False)
            whole = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)
            page.lay(image, whole if isinstance(quad, str) else np.asarray(quad, float), own=True)
        self.redo_page(page, change)

    def drop(self, page):
        super().drop(page)
        self.forget(page)

    @staticmethod
    def forget(page):
        """Стереть файлы листа."""
        for path in (page.raw, page.flat):
            try:
                os.remove(path)
            except OSError:
                pass

    @property
    def busy(self):
        return bool(self.coming or self.photos.unfinished_tasks) or any(p.state == "wait" for p in self.pages)

    @property
    def good(self):
        return [p for p in self.pages if p.state == "done"]

    def ask(self):
        pass                    # «снять кусок поближе» — только для нот

    def clear(self):
        for page in list(self.pages):
            self.drop(page)

    def close(self):
        super().close()
        self.wake.set()
        shutil.rmtree(self.home, ignore_errors=True)
