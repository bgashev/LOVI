"""Ход съёмки: кадры телефона → подсказки, снимки → страницы, страницы → очередь на чтение.

Разбор кадров, снимков и чтение идут в своих потоках; окно узнаёт о переменах сигналами."""
import base64
import io
import os
import queue
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QImage

from .. import bridge, store, toolwork
from ..phonecam import cert, pipe, server
from ..scan import flat, stack
from . import join, leaf, paper, reading, revive
from .reader import trace

PAGE = Path(__file__).with_name("camera.html")
PHOTO = 16 * 1024 * 1024            # самый большой снимок
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif")
TRIES = 2                           # столько раз просим переснять один кусок


class Page:
    """Один лист: фото, ровная страница, где на ней мутно и что прочиталось."""
    top = 0

    def __init__(self, flat, name=""):
        Page.top += 1
        self.id, self.name = Page.top, name
        self.flat, self.spots, self.cells = flat, [], None
        self.state, self.share, self.caption, self.error = "wait", 0.0, "", ""     # wait → read → done | fail
        self.result, self.stamp, self.tries = None, 0, 0
        self.stop = threading.Event()
        self.thumb = self.wide = None
        self.measure()

    def measure(self):
        self.cells, space, _ = paper.quality(self.flat)
        self.spots = paper.spots(self.cells)
        self.usual = space / (self.flat.width * min(1, 1800 / max(self.flat.size)))
        self.clean = paper.whiten(self.flat)
        self.face = paper.face(paper.grey(self.flat, 1100))
        self.stamp += 1                     # картинка сменилась: окно перерисует
        small = self.clean.convert("RGB")            # на экране бумага белая, как и для чтения
        small.thumbnail((1400, 1400), Image.LANCZOS)
        self.wide = picture(small)

    def card(self, side=360):
        """Маленькая копия для телефона."""
        small = self.flat.convert("RGB")
        small.thumbnail((side, side), Image.LANCZOS)
        out = io.BytesIO()
        small.save(out, "JPEG", quality=70)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()

    @property
    def doubts(self):
        """Номера тактов, которые стоит проверить: сеть не уверена, бумага мутная или программа решила не по листу."""
        if not self.result:
            return []
        return [n for n, (box, sure) in enumerate(self.result["bars"]) if self.shaky(n, box, sure)]

    def shaky(self, n, box, sure):
        return trace.worry(sure, [one for one in self.result.get("fixes", ()) if one["bar"] == n]) >= trace.ASK or self.foggy(box)

    def foggy(self, box):
        """Попал ли такт на мутный кусок заметной своей частью."""
        if not box:
            return False
        x0, y0, x1, y1 = box
        for a, b, c, d, _ in self.spots:
            over = max(0, min(x1, c) - max(x0, a)) * max(0, min(y1, d) - max(y0, b))
            if over > .25 * (x1 - x0) * (y1 - y0):
                return True
        return False


def shot_of(image, quad):
    """Снимок для экрана: маленькая копия и углы листа на ней по кругу от левого верхнего. Боком снятый лист тоже ляжет ровно."""
    if quad is None:
        return None, None
    small = image.convert("RGB")
    small.thumbnail((1100, 1100), Image.LANCZOS)
    points = np.asarray(quad, float)
    around = points[np.argsort(np.arctan2(points[:, 1] - points[:, 1].mean(), points[:, 0] - points[:, 0].mean()))]
    first = int(np.argmin(around.sum(axis=1)))
    return picture(small), [tuple(map(float, p)) for p in np.roll(around, -first, axis=0)]


def picture(image):
    image = image.convert("RGB")
    return QImage(image.tobytes(), image.width, image.height, image.width * 3, QImage.Format_RGB888).copy()


def opened(path):
    from .. import toolwork as work
    try:
        image = ImageOps.exif_transpose(work.load_picture(str(path))[0])
    except toolwork.Failed:
        raise
    except Exception:
        raise toolwork.Failed("картинка не открылась") from None
    return image.convert("RGB")


def sheets(path):
    """Страницы файла: картинка — одна, PDF — все."""
    if str(path).lower().endswith(".pdf"):
        from PySide6.QtCore import QSize
        from PySide6.QtPdf import QPdfDocument
        document = QPdfDocument()
        if document.load(str(path)) != QPdfDocument.Error.None_:
            raise toolwork.Failed("PDF не открылся: он повреждён или с паролем")
        for n in range(document.pageCount()):
            size = document.pagePointSize(n)
            k = 2900 / max(size.width(), size.height(), 1)
            made = document.render(n, QSize(max(1, round(size.width() * k)), max(1, round(size.height() * k))))
            made = made.convertToFormat(QImage.Format_RGBA8888)
            image = Image.frombuffer("RGBA", (made.width(), made.height()), bytes(made.constBits()), "raw", "RGBA",
                                     made.bytesPerLine(), 1)
            white = Image.new("RGB", image.size, "white")
            white.paste(image, mask=image.getchannel("A"))
            yield white
        document.close()
    else:
        yield opened(path)


def cut(image, quad):
    """Рамка листа отрезала бы ноты: снаружи остаются станы. На скане без фона за край бумаги порой сходит
    полоска тени или линейка стана, и лист терял целую систему."""
    data = paper.grey(image, 1400)
    rows = paper.staves(data, 15)
    rows = steady(rows, data.shape[0])      # стол, тень и клавиатура тоже дают «линейки», но не ровным рядом через лист
    y = [corner[1] * data.shape[0] for corner in quad]
    out = sum(not min(y) < row[1] < max(y) for row in rows)
    return len(rows) >= 12 and out > .2 * len(rows)


def steady(rows, high, least=5):
    """Только настоящие станы: одинаковый промежуток и продолжение хотя бы в пяти полосках рядом по высоте."""
    if not rows:
        return rows
    best = max(rows, key=lambda r: sum(abs(o[2] - r[2]) < .18 * r[2] for o in rows))[2]
    rows = [r for r in rows if abs(r[2] - best) < .25 * best]
    near = max(5 * best, high * .012)
    return [r for r in rows if len({o[0] for o in rows if abs(o[1] - r[1]) < near}) >= least]


def straight(image, quad=None, sure=True):
    """Фото или скан → ровный лист: по краю бумаги и по самим линейкам. Без углов ищем их сами; не нашлись — лист и так
    во весь кадр. sure=False — рамка осталась от живого кадра, край по ней не уточнить."""
    if quad is None:
        quad = leaf.find(image)
        if quad is not None and (paper.area(quad) > .96 or cut(image, quad)):
            quad = None
    if quad is None:
        image = paper.upright(image.convert("RGB"))
        lay = flat.settle(image, flat.WHOLE, image.size, bend=False)
        made = image if lay.move is None and lay.lean is None and not lay.turn else lay.draw(image)
    else:
        around = np.asarray(quad, float)
        if paper.upright(paper.flatten(image, around, 1400)).width != paper.flatten(image, around, 1400).width:
            around = np.roll(around, 1, 0)              # лежал боком
        made = flat.straighten(image, around, bend=sure)
    return paper.level(made)


def holes(pages):
    """pages — [{bars, numbers: [(такт листа, напечатанный номер)]}]."""
    out, done, base = [], 0, None           # base: насколько печатный счёт впереди нашего
    for n, page in enumerate(pages, 1):
        marks = [(done + bar, int(number)) for bar, number in page.get("numbers", ())]
        lags = [number - at for at, number in marks]
        # номерам верим, когда хотя бы два на странице говорят одно: один прочитанный наугад ничего не значит
        lag = next((v for v in lags if sum(abs(v - o) <= 1 for o in lags) >= 2), None)
        if lag is not None:
            if base is not None and lag - base > 2:
                out.append((n, done + base, done + lag - 1))
            base = lag
        done += len(page["bars"])
    return out


class Session(QObject):
    framed = Signal()               # пришёл разобранный кадр
    changed = Signal()              # подключение, страницы, ход чтения
    landed = Signal(object)         # новая страница готова: (Page)
    said = Signal(str)              # короткое сообщение человеку
    finished = Signal()             # на телефоне нажали «Готово»
    resumed = Signal()              # вернулись доснять
    EYE, ROAD = paper.Watcher, "notes"
    words = None                    # надписи страницы телефона, если они не про ноты

    def __init__(self):
        super().__init__()
        self.hub, self.road, self.problem, self.ip, self.ips = None, None, "", "", []
        self.find = bridge.addresses
        self.pages, self.fixing = [], None
        self.watcher = self.EYE()
        self.auto, self.seen = True, {"quad": None, "hint": "page", "share": 0.0, "staves": 0}
        self.latest, self.shown, self.rate = None, None, 0.0
        self.fresh = threading.Event()
        self.photos, self.jobs = queue.Queue(), queue.Queue()
        self.closed = threading.Event()
        self.by_hand = False
        self.shakes = 0             # сколько раз подряд снимок смазался
        self.misses = 0             # и сколько раз лист ушёл из кадра
        self.spare = None           # ещё один кадр той же серии: где-то он резче главного
        self.own, self.given = False, None      # телефон ищет лист и снимает сам; его контур к снимку
        self.resting = False        # на телефоне нажали «Готово»: камера погашена, связь ещё держим
        self.waiting = 0.0          # снимок заказан и ещё не пришёл
        self.net_share, self.net_error = None, ""
        for work in (self.watch, self.develop, self.read):
            threading.Thread(target=work, daemon=True).start()

    # --- связь ----------------------------------------------------------------------
    def open(self, accent="#ff5c39"):
        self.close_link()
        self.problem = ""
        self.ips = self.find()
        if not self.ips:
            self.problem = "Нет сети: подключись к Wi-Fi"
            return self.changed.emit()
        if self.ip not in self.ips:
            self.ip = self.ips[0]
        try:
            pair = cert.ensure(store.data_dir() / "phonecam", self.ip)
            self.hub = server.Hub(self.ip, {"mode": "video"}, self.got_frame, None, pair, page=PAGE,
                                  photo=self.got_photo, spare=self.got_spare, heard=self.heard, limit=PHOTO)
            self.hub.accent = accent
            words = self.words
            self.hub.words = lambda page: leaf.embed(words(page) if words else page)
            self.road = pipe.Pipe(self.hub, self.ips, self.ROAD, self)
            self.road.changed.connect(self.changed)
        except (OSError, ImportError, ValueError) as error:
            self.problem = f"Не получилось включить камеру: {error}"
        self.changed.emit()

    def close_link(self, thanks=False):
        hub, self.hub = self.hub, None
        road, self.road = self.road, None
        if road:
            (QTimer.singleShot(1500, road.stop) if thanks else road.stop())      # прощальные слова уходят той же дорогой
        self.resting = False
        self.latest = self.shown = None
        if hub:
            if thanks:
                hub.tell({"t": "end"})
                threading.Timer(1.2, hub.stop).start()      # дать прощальным словам дойти
            else:
                hub.stop()

    @property
    def link(self):
        """Адрес для кода: пока прямая дорога поднимается, пусто; не поднялась — адрес этого компьютера."""
        if not self.hub or self.road and self.road.state == "wait":
            return ""
        return self.road.url if self.road and self.road.state != "off" else self.hub.url

    @property
    def plain(self):
        """Телефон увидит предупреждение: код ведёт прямо на этот компьютер."""
        return bool(self.hub and self.road and self.road.state == "off")

    @property
    def phone(self):
        return self.hub.active if self.hub and not self.resting else None

    @property
    def asking(self):
        return self.hub.asking if self.hub else None

    def tick(self):
        if self.hub:
            self.hub.expire()

    # --- из потоков сети ---------------------------------------------------------------
    def got_frame(self, data):
        self.latest = data
        self.fresh.set()

    def got_spare(self, data):
        self.spare = data

    def got_photo(self, data):
        spare, self.spare = self.spare, None
        self.photos.put((data, spare))
        self.tell({"t": "got"})     # дошёл: телефон может его забыть

    def heard(self, message):
        kind = message.get("t")
        if kind == "ready":
            self.auto = message.get("auto") is not False
            self.own = self.watcher.rare = message.get("own") is True
            if self.resting:
                self.resting = False
                self.resumed.emit()
                self.changed.emit()
            if self.fixing:
                self.ask()
        elif kind == "quad":
            self.spare = None               # началась передача нового снимка: чужой запасной кадр ему не нужен
            try:
                quad = np.asarray(message.get("q"), float)
                self.given = quad if quad.shape == (4, 2) and np.isfinite(quad).all() and np.abs(quad).max() < 2 else None
            except (TypeError, ValueError):
                self.given = None
        elif kind == "hand":
            self.by_hand = True             # нажали сами: тот же лист значит «переснять»
        elif kind == "skip":
            self.skip()
        elif kind == "done" and self.hub:
            first, self.resting = not self.resting, True
            self.tell({"t": "rest"})        # телефон повторяет «Готово», пока не услышит ответ
            if first:
                self.give_up()
                self.finished.emit()

    def give_up(self):
        """Телефон отпустили, мутный кусок уже не переснимут: читаем как есть. Снимок в очереди сначала вклеим."""
        if self.resting and self.fixing and not self.photos.unfinished_tasks:
            self.skip()

    # --- поток кадров --------------------------------------------------------------------
    def watch(self):
        while not self.closed.is_set():
            if not self.fresh.wait(.3):
                continue
            self.fresh.clear()
            data, hub = self.latest, self.hub
            if data is None or hub is None or self.resting:
                continue
            try:
                self.watcher.colour = Image.open(io.BytesIO(data)).convert("RGB")
                grey = paper.grey(self.watcher.colour, paper.LIVE)
                if self.fixing:
                    seen = self.watcher.look_close(grey, self.fixing.usual)
                else:
                    seen = self.watcher.look(grey)
            except Exception:
                continue                    # один битый кадр съёмку не останавливает
            self.seen = seen
            quad = seen["quad"]
            hub.tell({"t": "see", "q": None if quad is None else [[round(float(v), 4) for v in p] for p in quad],
                      "hint": seen["hint"], "share": round(seen["share"], 2), "can": seen["hint"] in ("ok", "hold")})
            if seen["share"] >= 1 and self.auto and (self.fixing or not self.own) and time.monotonic() > self.waiting:
                self.waiting = time.monotonic() + 7
                hub.tell({"t": "shoot"})
            self.framed.emit()

    # --- поток снимков --------------------------------------------------------------------
    def develop(self):
        while not self.closed.is_set():
            try:
                data, spare = self.photos.get(timeout=.3)
            except queue.Empty:
                continue
            try:
                image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
                if spare:
                    image = self.sharper(image, spare)
                self.mend(image) if self.fixing else self.take(image)
            except Exception:
                self.tell({"t": "again", "hint": "blur"})
                self.watcher.rearm()
            finally:
                self.photos.task_done()
            self.give_up()
            self.waiting = 0.0
            self.changed.emit()

    @staticmethod
    def sharper(image, spare):
        """Главный кадр серии, а где он смазан — куски второго."""
        try:
            return stack.merge([image, ImageOps.exif_transpose(Image.open(io.BytesIO(spare))).convert("RGB")])[0]
        except Exception:
            return image                    # не сложилось: лучший кадр и сам по себе годится

    def tell(self, message):
        if self.hub:
            self.hub.tell(message)

    def live_quad(self):
        """Контур из живого кадра: свой у телефона точнее, он снят в тот же миг."""
        quad, self.given = self.given, None
        return self.seen["quad"] if quad is None else quad

    def corners(self, image):
        """Углы листа на снимке: (рамка или None, можно ли ей верить). Живой кадр снят на миг раньше, и рука могла уйти:
        его рамка только подсказывает, где искать, а верим ей, лишь когда на снимке там правда край бумаги."""
        live, quad = self.live_quad(), leaf.find(image)
        if quad is None and live is not None:
            quad = leaf.near(image, live)
        if quad is not None:
            return quad, True
        return (None, False) if live is None else (np.asarray(live, float), flat.holds(image, live))

    def take(self, image):
        quad, sure = self.corners(image)
        by_hand, self.by_hand = self.by_hand, False
        if not by_hand and not self.resting and self.misses < 2 and quad is not None and (not sure or paper.cut(paper.grey(image, paper.LIVE), quad)):
            self.misses += 1            # камеру дёрнули: лист ушёл из рамки или за край снимка
            self.watcher.rearm()
            return self.tell({"t": "again", "hint": "back" if sure else "hold"})
        self.misses = 0
        page = Page(straight(image, quad, sure))
        page.shot, page.corners = shot_of(image, quad)
        if len(paper.staves(paper.grey(page.flat, 1800))) < 3:
            self.watcher.rearm()
            return self.tell({"t": "again", "hint": "music"})
        if paper.shaken(page.flat) and self.shakes < 2 and not self.resting:       # дважды просим повторить, дальше верим человеку
            self.shakes += 1
            self.watcher.rearm()
            return self.tell({"t": "again", "hint": "shake"})
        self.shakes = 0
        again = next((p for p in self.pages if paper.alike(p.face, page.face) > paper.SAME), None)
        if again is not None and not by_hand:
            self.watcher.taken([p.face for p in self.pages])
            return self.tell({"t": "again", "hint": "next"})
        if again is not None:
            again.stop.set()
            self.pages[self.pages.index(again)] = page
        else:
            self.pages.append(page)
        self.tell({"t": "page", "n": len(self.pages), "img": page.card()})
        self.settle(page)
        self.landed.emit(page)
        self.changed.emit()

    def settle(self, page):
        """Страница снята. Есть мутный кусок — просим подойти ближе, нет — читаем."""
        if page.spots and page.tries < TRIES and not self.resting:
            self.fixing = page
            self.watcher.rearm()
            return self.ask()
        self.fixing = None
        self.watcher.taken([p.face for p in self.pages])
        self.tell({"t": "fix", "spots": []})
        self.jobs.put(page)

    def ask(self):
        page = self.fixing
        worst = max(page.spots, key=lambda s: (s[2] - s[0]) * (s[3] - s[1]))
        self.tell({"t": "fix", "img": page.card(), "spots": [[*(round(v, 3) for v in worst[:4]), worst[4]]]})

    def mend(self, image):
        page = self.fixing
        worst = max(page.spots, key=lambda s: (s[2] - s[0]) * (s[3] - s[1]))
        made = paper.patch(page.flat, image, worst[:4])
        page.tries += 1
        if made is None:
            self.said.emit("Не узнал этот кусок: захвати чуть больше вокруг")
            if page.tries < TRIES + 1 and not self.resting:
                self.watcher.rearm()
                return self.tell({"t": "again", "hint": "close"})
        else:
            page.flat = made
            page.measure()
            page.tries = 0 if len(page.spots) and page.stamp < 5 else page.tries
        self.settle(page)
        self.changed.emit()

    def skip(self):
        page, self.fixing = self.fixing, None
        if page:
            page.tries = TRIES
            self.settle(page)
            self.changed.emit()

    # --- страницы -------------------------------------------------------------------------
    def bring(self, paths):
        """Картинки и PDF — тем же путём, что и снимки."""
        def work():
            for path in paths:
                try:
                    for n, image in enumerate(sheets(path)):
                        page = Page(straight(image), os.path.basename(str(path)))
                        self.pages.append(page)
                        self.jobs.put(page)
                        self.landed.emit(page)
                        self.changed.emit()
                except toolwork.Failed as problem:
                    self.said.emit(f"{os.path.basename(str(path))}: {problem}")
                except Exception:
                    self.said.emit(f"{os.path.basename(str(path))}: не открылось")
        threading.Thread(target=work, daemon=True).start()

    def drop(self, page):
        page.stop.set()
        if page in self.pages:
            self.pages.remove(page)
        if page is self.fixing:
            self.fixing = None
            self.tell({"t": "fix", "spots": []})
            self.watcher.rearm()
        self.changed.emit()

    def move(self, page, place):
        self.pages.remove(page)
        self.pages.insert(place, page)
        self.changed.emit()

    def turn(self, page):
        page.stop.set()
        fresh = Page(page.flat.transpose(Image.ROTATE_270), page.name)
        self.pages[self.pages.index(page)] = fresh
        self.jobs.put(fresh)
        self.changed.emit()

    def redo(self, page):
        """Повторить неудавшееся чтение."""
        page.state, page.error, page.share = "wait", "", 0.0
        page.stop.clear()
        self.jobs.put(page)
        self.changed.emit()

    # --- поток чтения -----------------------------------------------------------------------
    def read(self):
        while not self.closed.is_set():
            try:
                page = self.jobs.get(timeout=.3)
            except queue.Empty:
                continue
            if page.stop.is_set():
                continue
            halted = lambda: page.stop.is_set() or self.closed.is_set()

            def progress(share, caption=""):
                page.share, page.caption = share, caption
                self.changed.emit()
            page.state, page.share = "read", 0.0
            self.changed.emit()
            try:
                if not reading.ready():
                    reading.prepare(lambda s, _="": progress(s * .5, f"Качаю нейросеть · {s * 100:.0f}%"), halted)
                try:
                    page.result = self.decipher(page, progress, halted)
                except toolwork.Cancelled:
                    raise
                except toolwork.Failed:
                    raise                           # на листе правда нет нот: второй раз не поможет
                except Exception:                   # сбой на ровном месте (память, упал помощник): пробуем ещё раз сами
                    page.result = self.decipher(page, progress, halted)
                if page.result.get("turned"):       # лежал вверх ногами: на экране и в сверке он тоже встаёт как надо
                    page.flat = page.flat.transpose(Image.ROTATE_180)
                    page.measure()
                page.state, page.share = "done", 1.0
            except toolwork.Cancelled:
                page.state = "wait"
            except Exception as problem:
                page.state, page.error = "fail", str(problem)[:120] or "не получилось"
            self.changed.emit()

    @staticmethod
    def decipher(page, progress, halted):
        """Обычный лист читаем как есть. Если сеть сама не уверена в прочитанном, лист, похоже, испорчен:
        отделяем печать от пятен и карандаша и читаем ещё раз, а оставляем то, в чём уверенности больше."""
        first = problem = None
        try:
            first = reading.page(page.clean, progress, halted)
        except toolwork.Cancelled:
            raise
        except toolwork.Failed as error:
            problem = error
        if first is not None and revive.sure(first) >= revive.FINE:
            return first
        try:
            made = revive.print_of(page.flat.convert("RGB"), halted)
            if made is None:
                raise toolwork.Cancelled()
            second = reading.page(made, lambda share, _="": progress(share, "Лист испорчен, восстанавливаю печать"), halted)
        except toolwork.Cancelled:
            raise
        except Exception:                           # не вышло восстановить: остаётся первое чтение
            if first is None:
                raise problem from None
            return first
        return second if first is None or revive.sure(second) > revive.sure(first) - revive.LEAN else first

    # --- итог ------------------------------------------------------------------------------
    @property
    def busy(self):
        return bool(self.photos.unfinished_tasks) or any(p.state in ("wait", "read") for p in self.pages)

    @property
    def good(self):
        return [p for p in self.pages if p.result]

    @property
    def lost(self):
        """Номера страниц, которые не прочитались: без них партитура будет с дырой."""
        return [n + 1 for n, p in enumerate(self.pages) if not p.result]

    @property
    def holes(self):
        """Где между страницами пропали такты: [(номер страницы, с какого такта, по какой)]. Сверяем номера, напечатанные
        на листах, со своим счётом: страницу могли просто не снять."""
        return holes([p.result for p in self.good])

    def gather(self):
        """(партитура, места по тактам: (Page, рамка, уверенность, правки не по листу))"""
        pages = self.good
        score, places = join.together([p.result for p in pages])
        return score, [(pages[n], box, min(sure, .5) if pages[n].foggy(box) else sure, own) for n, box, sure, own in places]

    def close(self):
        self.closed.set()
        for page in self.pages:
            page.stop.set()
        self.close_link()
