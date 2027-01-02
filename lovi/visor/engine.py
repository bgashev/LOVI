"""Visor на ходу: камера → рука → жесты → мышь.

Кадры берёт Qt в главном потоке, сети и мышь работают в своём, чтобы окно не тормозило. Наружу уходит
только снимок состояния для окна и капсулы. Один общий на программу: страницу закрыли, а он работает."""
import math
import struct
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage

from . import custom, enroll, face, facemesh, gestures, headaim, latency, magnet, mouse, owner, posenet, sound, tracker as tracking, watch, window, youtube
from .mover import Mover
from .. import journal

WIDE = 640                 # ширина кадра для сетей
SHOW = 1280                # ширина кадра для окна: картинку не режем до размера сетей
DOZE = .1                  # спящий смотрит 10 раз в секунду
STRICT = .03                # насколько строже сравниваем с образцами, где голова повёрнута
PAUSE = 1.5                # тронули настоящую мышь: столько молчим
SILENT = 5.0               # камера не даёт кадров: ошибка
SLOW = 22                  # кадров в секунду: меньше — курсор идёт рывками
FISTS = 1.0                # два кулака держать столько
QUIET = ("sleep", "lost", "rest")      # пока рука ничего не делает, чёлка может говорить о лице


# «Подстроить под руку»: что по очереди показать и сколько держать
STEPS = {"open": "Раскрытая ладонь", "fist": "Кулак", "point": "Один указательный палец", "two": "Два пальца",
         "pinch": "Сомкни большой и указательный", "idle": "Расслабь руку и двигай ею"}
STEP_TIME, STEP_SKIP = 3.2, 1.0      # первую секунду не берём: руку ещё складывают


def settings_of(host):
    saved = getattr(host, "settings", None) or {}
    kept = saved.get("visor")
    kept = dict(kept) if isinstance(kept, dict) else {}
    out = {**gestures.DEFAULTS, "yield": True, "ring": True, "sound": False, "background": False, "camera": "",
           "taught": False, "auto": True, "offered": bool(kept),   # урок уже предлагали: сам не выскакивает
           "owner": [], "views": [], "onlyme": True, "eyes": True, "lock": False, "blur": False, "pause": False, "screens": False,
           "custom": [], "mine": {}, "gpu": True, "head": False, "smart": True}
    for key, value in out.items():
        got = kept.get(key, value)
        if isinstance(value, bool):
            out[key] = got if isinstance(got, bool) else value
        elif isinstance(value, float):
            out[key] = float(got) if isinstance(got, (int, float)) and 0 <= got <= 1 else value
        elif key == "custom":
            out[key] = [dict(one) for one in got if custom.good(one)] if isinstance(got, list) else []
            out[key] = custom.trim(out[key])
        elif key == "mine":            # образцы поз твоей руки
            out[key] = {name: one for name, one in got.items() if name in STEPS and name != "idle"
                        and custom.good({**one, "id": name, "action": name} if isinstance(one, dict) else one)
                        } if isinstance(got, dict) else {}
        elif key == "owner":
            good = isinstance(got, list) and len(got) == owner.SIZE and all(isinstance(v, (int, float)) for v in got)
            out[key] = list(got) if good else []
        elif key == "views":            # образцы с поворотом головы: слева, справа, сверху, снизу
            out[key] = [list(one) for one in got[:4] if isinstance(one, list) and len(one) == owner.SIZE
                        and all(isinstance(v, (int, float)) for v in one)] if isinstance(got, list) else []
        else:
            out[key] = got if isinstance(got, str) else value
    out["mode"] = "media" if out["mode"] == "media" else "pad"      # «указку» с рамкой убрали: она стала тачпадом
    return out


def stiffness(smooth):
    """Жёсткость пружины курсора: больше плавности — мягче."""
    return 46 - 18 * smooth


def cameras():
    """[(id, название)] камер компьютера."""
    from PySide6.QtMultimedia import QMediaDevices
    return [(bytes(c.id()).decode("utf-8", "replace"), c.description()) for c in QMediaDevices.videoInputs()]


def best(width, height, fps):
    """Чем меньше, тем лучше. Сначала плавность (до 30 кадров), потом чёткость (ближе к 1280×720),
    и из равных тот, где кадров больше (до 60)."""
    fps = min(round(fps), 60)
    return -min(fps, 30), abs(width * height - 1280 * 720), -fps


class FaceLoop(threading.Thread):
    """Сетка лица в своём потоке: берёт самый свежий кадр камеры и не ждёт, пока разберут руки и лица,
    поэтому не отстаёт от головы. Лица от поиска нужны только чтобы зацепиться."""
    PACE = 1 / 45       # чаще не нужно: камера столько и не даёт

    def __init__(self, faces):
        super().__init__(daemon=True, name="visor-face")
        self.faces = faces                       # () → что сейчас нашёл поиск лиц
        self.ready, self.lock = threading.Event(), threading.Lock()
        self.frame, self.mesh = None, None
        self.out = None                          # (точки в долях кадра, они же с глубиной) или None
        self.over = False

    def give(self, image):
        """QImage из камеры или уже готовый кадр PIL; берётся только последний."""
        with self.lock:
            self.frame = image
        self.ready.set()

    def drop(self):
        """Сетка не нужна: забываем, где было лицо."""
        self.give(False)
        self.out = None

    def run(self):
        from PIL import Image
        while not self.over:
            self.ready.wait(.25)
            self.ready.clear()
            with self.lock:
                image, self.frame = self.frame, None
            if image is None or self.over:
                continue
            if image is False:
                if self.mesh is not None:
                    self.mesh.points = None
                self.out = None
                continue
            started = time.monotonic()
            try:
                if isinstance(image, QImage):
                    if image.width() > WIDE:
                        image = image.scaledToWidth(WIDE, Qt.SmoothTransformation)
                    image = Image.frombytes("RGB", (image.width(), image.height()), bytes(image.constBits()),
                                            "raw", "RGB", image.bytesPerLine())
                if self.mesh is None:
                    self.mesh = facemesh.Mesh()
                points = self.mesh.follow(image, self.faces())
                self.out = None if points is None else (points / (image.width, image.height), self.mesh.solid)
            except Exception:                    # сетка только рисунок: без неё Visor работает дальше
                self.out, self.over = None, True
            time.sleep(max(self.PACE - (time.monotonic() - started), 0))

    def stop(self):
        self.over = True
        self.ready.set()


class Worker(threading.Thread):
    """Разбирает по одному кадру; пока занят, новые пропускаются."""

    def __init__(self, engine):
        super().__init__(daemon=True, name="visor")
        self.engine = engine
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.frame = None
        self.over = False
        self.busy = False
        self.paused_till, self.why = 0.0, ""
        self.fists = 0.0
        self.count = 0
        self.last = 0.0
        self.faces, self.mouth, self.looked = None, None, 0.0
        self.mouthed = 0.0          # когда лицо видели в последний раз
        self.face_loop = None       # сетка лица в своём потоке
        self.level, self.levelled = None, 0.0      # как голова стоит обычно: камера не всегда напротив
        self.told = ("", 0.0)       # после «тсс» чёлка недолго говорит, что стало со звуком
        self.lean = None            # насколько главная рука похожа на правую
        self.duo = gestures.Duo()   # из двух рук командует та, что показывает жест
        self.mine = 0.0             # до этого мига нажатия клавиш наши собственные
        self.watch = watch.Watch()
        self.seen_faces = []
        self.numbers = None         # сеть, что узнаёт хозяина: открывается, когда есть кого узнавать
        self.me, self.checked, self.strikes, self.gone_at = None, 0.0, 0, 0.0
        self.enrolling = None       # идёт «Запомнить меня»: enroll.Enrollment
        self.loud, self.listened = sound.Loud(), 0.0
        self.note = ("", 0.0)       # короткая новость про лицо: что и до какого мига
        self.aim = headaim.HeadAim()
        self.places = {}            # где был курсор на каждом мониторе
        self.did = ""               # что сделал свой жест
        self.lit, self.dim = 0.0, ""

    def see(self, picture, found, now):
        """Лица кадра: пять раз в секунду, а пока Visor ждёт кивка, вдвое чаще."""
        settings = self.engine.brain.settings
        wanted = (self.engine.watching or found is not None or self.enrolling or settings["eyes"] or settings["head"]
                  or settings["lock"] or settings["blur"]
                  or settings["pause"] or settings["screens"] or settings["owner"])
        if not wanted:
            self.seen_faces = []
        elif now - self.looked >= (.07 if self.watch.veil else .2):
            if self.faces is None:
                self.faces = face.Faces()
            self.seen_faces, self.looked = self.faces.every(picture), now
            mouth = face.mouth(self.seen_faces)
            # рука закрыла лицо, и поиск его потерял: помним, где оно было, иначе чешущая глаз рука станет жестом
            if mouth is not None:
                self.mouth, self.mouthed = mouth, now
            elif now - self.mouthed > 2.0:
                self.mouth = None
        return self.seen_faces

    def skin(self, picture, faces):
        """Сетка лица, в долях кадра: для картинки камеры и чтобы лицо в чёлке крутилось вместе с тобой.
        Пока не нужно ни то, ни другое, не считаем."""
        watching = self.engine.watching
        if not (watching or self.engine.brain.settings["eyes"] or self.engine.brain.settings["head"]):
            if self.face_loop is not None:
                self.face_loop.drop()
            return None
        if self.face_loop is None:
            self.face_loop = FaceLoop(lambda: self.seen_faces)
            self.face_loop.start()
        if not watching:                # окно видно — кадры ей даёт сама камера, все подряд
            self.face_loop.give(picture)
        out = self.face_loop.out
        return out[0] if watching and out is not None else None

    def flip_sound(self, now):
        quiet = self.engine.toggle_sound()
        if quiet is not None:
            self.told = ("muted" if quiet else "loud", now + 1.8)

    def look(self, found):
        """(палец у губ, рука у лица). Второе: False — нет; True — пальцы на самом лице; "beside" — рука
        рядом с лицом, но прямые пальцы его не трогают: тут может быть и нарочный жест."""
        if found is None:
            return False, False
        points, world = found.points, found.world
        shush = (gestures.straight(world, gestures.FINGERS[0]) and not gestures.straight(world, gestures.FINGERS[1])
                 and not gestures.straight(world, gestures.FINGERS[2]) and face.at_lips(points, self.mouth))
        if shush or not face.touching(points, self.mouth):
            return shush, False
        out = [tip for mcp, pip, tip in gestures.FINGERS if gestures.straight(world, (mcp, pip, tip))]
        return shush, True if face.covers(points, self.mouth, out) else "beside"

    def know(self, picture, faces, now):
        """Хозяин ли перед камерой: True, False или None, когда сказать нечего. Один сбой не считается."""
        known = self.engine.brain.settings["owner"]
        if not known or not faces:
            self.gone_at = self.gone_at or now
            if not known or now - self.gone_at > 1.5:
                self.me, self.strikes = None, 0
            return self.me
        self.gone_at = 0.0
        if now - self.checked < (2.0 if self.me else 1.0 if self.me is not None else .25):     # узнавание самое тяжёлое
            return self.me
        self.checked = now
        if self.numbers is None:
            self.numbers = owner.Numbers()
        views = self.engine.brain.settings.get("views") or []
        best = -1.0
        for found in faces[:2]:
            vector = self.numbers.of(picture, found["marks"])
            # образцов несколько, и случайно похожим на один из них чужому стать проще: с ними строже
            best = max(best, owner.like(vector, known), *(owner.like(vector, view) - STRICT for view in views))
        if best >= owner.SAME:
            if self.me is not True:
                self.note = ("me", now + 1.8)
            self.me, self.strikes = True, 0
        elif best < owner.OTHER:
            self.strikes += 1
            if self.strikes >= 3:
                self.me = False
        return self.me

    def enroll(self, picture, faces, now, shot):
        """«Запомнить меня»: лицо прямо и по кругу, см. enroll.py."""
        def numbers(marks):
            if self.numbers is None:
                self.numbers = owner.Numbers()
            return self.numbers.of(picture, marks)
        state = self.enrolling.update(faces, now, numbers)
        shot["enroll"] = state
        if state["stage"] == "done":
            shot["enrolled"], shot["views"] = state["owner"], state["views"]
            self.enrolling, self.me, self.note = None, True, ("me", now + 2.2)
        elif state["stage"] == "failed":
            self.enrolling, shot["enroll_failed"] = None, True

    def face_step(self, picture, faces, found, stranger, now):
        """Что лицо велит сделать прямо сейчас."""
        engine, system, mover = self.engine, self.engine.mouse, self.engine.mover
        settings = engine.brain.settings
        if settings["pause"] and sound.AVAILABLE and now - self.listened >= .5:
            self.listened = now
            self.loud.tick(now)
        if engine.veil_off:
            engine.veil_off = False
            self.watch.dismiss(now)
        events = self.watch.update(
            faces, now, hand=found is not None and not stranger, idle=system.idle(),
            settings={} if engine.school is not None or self.enrolling else settings, screens=engine.sides(),
            playing=(lambda: self.loud.playing(now)) if sound.AVAILABLE else None, others=stranger)
        for event in events:
            kind = event[0]
            if kind in ("pause", "resume"):
                self.mine = now + .5
                mover.apply([("media", "play")], now)
                if kind == "resume":
                    self.note = ("resumed", now + 1.6)
            elif kind == "lock":
                mover.halt(engine.brain.let_go())
                engine.lock()
            elif kind == "screen":
                self.jump(event[1], now)
            elif kind in ("yes", "no"):
                self.note = (kind, now + 1.5)

    def sample(self, world, now):
        """Замер щипка под руку: две секунды сомкнутых пальцев."""
        engine = self.engine
        if world is not None:
            engine.samples.append(gestures.pinches(world)[0])
        if now >= engine.measure_till:
            engine.measure_till = 0.0
            engine.measured_pinch.emit(gestures.pinch_level([v for v in engine.samples if v < .6]) or 0.0)

    def light(self, picture, faces, now):
        """Раз в секунду: хватает ли света и не окно ли за спиной."""
        if now - self.lit < 1.0:
            return
        self.lit = now
        grey = picture.convert("L")
        box = faces[0]["box"] if faces else None
        whole = float(np.asarray(grey.resize((32, 18))).mean())
        if box is None:
            self.dim = "Темно: добавь света" if whole < 45 else ""
            return
        x, y, wide, high = (int(v) for v in box)
        near = float(np.asarray(grey.crop((x, y, x + max(wide, 1), y + max(high, 1))).resize((16, 16))).mean())
        self.dim = ("Свет за спиной: повернись к нему" if near < 80 and whole > near * 1.5
                    else "Темно: добавь света" if near < 60 else "")

    def own(self, actions, now):
        """Свой жест сработал: превращаем его действие в нажатия, остальное делаем сами."""
        engine, out = self.engine, []
        for action in actions:
            if action[0] != "custom":
                out.append(action)
                continue
            what = action[1]
            self.note = ("did", now + 1.6)
            self.did = custom.title(what, engine.scenarios())
            self.mine = now + .5
            if what.startswith("hot:"):
                engine.scenario.emit(what[4:])
            elif what == "mute":
                engine.toggle_sound()
            elif what == "dictate":
                self.mine = now + 3.0           # вставка текста — не «человек взял клавиатуру»
                engine.dictate.emit()
            elif what == "lock":
                engine.mover.halt(engine.brain.let_go())
                engine.lock()
            elif what in ("play", "next", "prev"):
                engine.mover.apply([("media", what)], now)
            elif what in ("desktop", "app_next", "overview"):
                engine.mover.apply([("action", what)], now)
            elif what in ("shot", "snip"):
                engine.capture.emit(what)       # чёлка сначала прячется, чтобы не попасть в снимок
            elif what in ("enter", "space", "esc"):
                engine.mover.apply([("key", what)], now)
        return out

    def steer(self, actions, hand, now):
        """Наведение головой: пока ведёшь рукой, поворот головы переносит курсор в нужную часть экрана."""
        brain = self.engine.brain
        pose = None
        if (brain.settings["head"] and brain.settings["mode"] != "media" and hand is not None and brain.state == "move"
                and not brain.held and self.face_loop is not None and self.face_loop.out is not None):
            yaw, pitch, _ = facemesh.pose(self.face_loop.out[1])
            if self.level is not None:
                pose = (yaw, pitch)
        if pose is None:
            self.aim.reset()
            return []
        move = self.aim.update(pose, self.level, brain.screen, now)
        return [move] if move else []

    def jump(self, side, now):
        """Голова повернулась к другому монитору: курсор туда, где был там в прошлый раз."""
        engine, mover = self.engine, self.engine.mover
        rect = engine.screen_at(side)
        if rect is None or engine.brain.state == "drag":
            return
        here = mover.target()
        for one, (x, y, wide, high) in engine.monitors.items():
            if x <= here[0] < x + wide and y <= here[1] < y + high:
                self.places[one] = here
        x, y = self.places.get(side, (rect[0] + rect[2] / 2, rect[1] + rect[3] / 2))
        mover.apply([("to", x, y)], now)
        self.note = ("screen", now + 1.3)

    def told_face(self, state, now):
        """(состояние, пояснение) для чёлки с учётом лица."""
        if self.enrolling:
            return "enroll", f"Запоминаю лицо: {self.enrolling.count()}%"
        if self.watch.veil:
            return "onlooker", ""
        if self.me is False and self.engine.brain.settings["onlyme"]:
            return "stranger", ""
        if self.watch.countdown:
            return "leaving", f"Замок через {self.watch.countdown} с"
        if self.note[0] == "did" and now < self.note[1]:
            return "did", self.did
        if state in QUIET:
            if now < self.note[1]:
                return self.note[0], ""
            if self.watch.paused:
                return "looked_away", ""
        return state, ""

    def head(self):
        """(поворот, наклон, к плечу) головы в радианах: для лица в чёлке."""
        eyes = self.engine.brain.settings["eyes"]
        if not (eyes or self.engine.brain.settings["head"]):     # голова нужна чёлке или наведению
            return None
        out = None if self.face_loop is None else self.face_loop.out
        if out is None:
            if not (eyes and self.watch.there):
                return None
            return (self.watch.yaw * 1.4, self.watch.pitch * 2.5, 0.0)       # сетки нет: грубо, по пяти точкам
        yaw, pitch, roll = facemesh.pose(out[1])
        now = time.monotonic()
        dt, self.levelled = min(now - self.levelled, .5), now
        if self.level is None:
            self.level = [max(-.6, min(.6, yaw)), max(-.6, min(.6, pitch))]
        for i, value in enumerate((yaw, pitch)):
            # привыкаем к тому, как стоит камера: рядом с обычным быстро, к далёкому медленно, но тоже привыкаем.
            # Раньше далёкое не учитывалось совсем: запомнил неудачный первый кадр — и «смотришь вниз» навсегда
            away = abs(value - self.level[i])
            if away < .7:
                self.level[i] += (value - self.level[i]) * dt / (3 if away < .15 else 15)
        return (yaw - self.level[0], pitch - self.level[1], roll) if eyes else None

    def give(self, image):
        with self.lock:
            self.frame = image
        self.ready.set()

    def stop(self):
        self.over = True
        self.ready.set()
        if self.face_loop is not None:
            self.face_loop.stop()

    def run(self):
        engine = self.engine
        try:
            from .tracker import Tracker
            tracker = engine.tracker or Tracker()
            while not self.over:
                self.ready.wait(.25)
                self.ready.clear()
                with self.lock:
                    image, self.frame = self.frame, None
                if image is None or self.over:
                    continue
                self.busy = True
                began = time.monotonic()
                self.step(tracker, image)
                engine.stages.add(max(0.0, began - engine.given), time.monotonic() - began)
                self.busy = False
        except Exception as error:                  # сети не открылись или мышь отказала
            if not self.over:
                engine.broke.emit(f"Visor остановился: {error}")
        finally:
            if engine.mover is not None:
                engine.mover.stop()
            engine.mouse.release()

    def step(self, tracker, image):
        from PIL import Image
        engine, brain, system = self.engine, self.engine.brain, self.engine.mouse
        mover = engine.mover
        width, height = image.width(), image.height()
        picture = Image.frombytes("RGB", (width, height), bytes(image.constBits()), "raw", "RGB", image.bytesPerLine())
        now = time.monotonic()
        dt, self.last = now - self.last if self.last else 1 / 30, now
        settings = brain.settings
        if brain.awake and system.escape():
            engine.panicked.emit()
            self.over = True
            return
        found = tracker.find(picture)
        hand = pair = None
        other = None
        scale = (width, height)
        if found is not None:
            hand = (found.points / scale, found.world)
        # вторая рука: следим за ней так же, а заново по всему кадру ищем раз в восемь кадров
        self.count += 1
        # пока главная рука ничего не делает, вторую ищем часто: ей может быть что сказать
        idle = brain.state in ("rest", "sleep", "face")
        # свои жесты двумя руками (или их запись): вторая рука нужна сразу, а не через треть секунды
        eager = idle or engine.school is None and (brain.hush or any(custom.two(one) for one in settings.get("custom") or []))
        second = tracker.second(picture, found, self.count % (2 if eager else 6) == 0)
        released = []
        if second is not None:
            hands = [(h.points / scale, h.world) for h in (found, second)]
            if self.duo.choose(hands[0], hands[1], brain, now, width / height):
                tracker.swap()
                found, second = second, found
                hand, self.lean = (found.points / scale, found.world), None
                released = brain.switch(self.duo.trail[0])
                if released and engine.school is None:
                    mover.halt(released)
        else:
            self.duo.want = 0.0
        if found is None:
            self.lean = None
        else:               # левая или правая: копим несколько кадров, чтобы не мигало
            self.lean = float(found.right) if self.lean is None else self.lean + .25 * (found.right - self.lean)
        if second is not None:
            pair = (second.points / scale, second.world)
            other = pair[0]
        # два кулака: выключить совсем
        if (brain.awake and not brain.hush and pair and gestures.pose(found.world) == gestures.pose(second.world) == "fist"
                and gestures.upright(hand[0], width / height) and gestures.upright(pair[0], width / height)):
            self.fists = self.fists or now
            if now - self.fists >= FISTS:
                engine.panicked.emit()
                self.over = True
                return
        else:
            self.fists = 0.0
        faces = self.see(picture, found, now)
        skin = None if engine.school is not None else self.skin(picture, faces)
        stranger = self.know(picture, faces, now) is False and settings["onlyme"]
        extra = {}
        if self.enrolling:
            self.enroll(picture, faces, now, extra)
        self.face_step(picture, faces, found, stranger, now)
        if self.over:
            return
        if stranger:                  # чужие руки не управляют
            found_hand, hand, pair = hand, None, None
        lips, at_face = self.look(None if stranger else found)
        school = engine.school
        if school is not None:          # обучение: жесты идут в учебное поле, настоящую мышь не трогаем
            actions = released + brain.update(hand, now, dt, school.at, lips, at_face, width / height, pair)
            engine.seen.emit({"image": image, "points": None if hand is None else hand[0], "state": brain.state,
                              "pose": brain.pose, "progress": brain.progress, "awake": brain.awake,
                              "click": any(a[0] in ("down", "click") for a in actions), "actions": actions,
                              "since": brain.since, "long": brain.long, "other": other,
                              "right": None if self.lean is None else self.lean > .5,
                              "face": self.head(), "veil": False, "note": "", **extra})
            return
        if engine.measure_till:
            if engine.steps:
                engine.collect(None if hand is None else found.world, None if hand is None else hand[0], now)
            else:
                self.sample(None if hand is None else found.world, now)
        self.light(picture, faces, now)
        paused = False
        # «Пульт» курсором не водит, значит и уступать нечего: мышь и клавиши ему не мешают
        if brain.awake and settings["yield"] and settings["mode"] != "media":
            moved = mover.take()
            typed = now > self.mine and system.typing()      # свои клавиши за человека не принимаем
            if moved or typed:
                self.paused_till, self.why = now + PAUSE, "Ты двинул мышь" if moved else "Ты нажал клавишу"
                mover.halt(brain.let_go())
            paused = now < self.paused_till
        else:
            mover.take()                                     # движения за это время не копим
        click = False
        if paused:
            brain.seen = now
            brain.euro.reset()
            brain.last = None
            mover.halt()
            # «тсс» мышь не двигает, так что пауза из-за мыши или клавиш ему не помеха
            if brain.shush(None if hand is None else hand[0], lips and hand is not None, now):
                self.flip_sound(now)
        else:
            actions = brain.update(hand, now, dt, mover.target(), lips, at_face, width / height, pair)
            if self.over:
                return
            if any(action[0] == "mute" for action in actions):
                actions = [action for action in actions if action[0] != "mute"]
                self.flip_sound(now)
            actions = self.own(actions, now)
            actions = self.steer(actions, hand, now) + actions
            for action in actions:
                if action[0] in ("like", "dislike"):
                    youtube.press_later(action[0])
                    self.told = (action[0] + "d", now + 1.4)
                elif action[0] == "media" and action[1] == "play":
                    self.told = ("played", now + 1.2)
                elif action[0] == "key":
                    self.told = ("sent_" + action[1], now + 1.0)
            if any(action[0] in ("zoom", "key", "media") for action in actions):
                self.mine = now + .5
            actions = [action for action in actions if action[0] not in ("like", "dislike")]
            mover.apply(actions, now)
            click = any(action[0] in ("down", "click") for action in actions)
        state = self.told[0] if now < self.told[1] else "pause" if paused and brain.state != "shush" else brain.state
        state, words = self.told_face(state, now)
        if not words and state in QUIET:
            words = self.dim or engine.slow_note()
        if state == "pause":
            words = self.why
        if stranger:
            hand = found_hand
        engine.seen.emit({"image": image, "points": None if hand is None else hand[0], "state": state,
                          "world": None if hand is None else hand[1],
                          "face": self.head(), "skin": skin, "veil": self.watch.veil, "note": words, **extra,
                          "pose": brain.pose, "progress": brain.progress, "awake": brain.awake,
                          "click": click, "dim": self.dim, "since": brain.since, "long": brain.long, "other": other,
                          "other_world": None if second is None or stranger else second.world,
                          "right": None if self.lean is None else self.lean > .5})


class Engine(QObject):
    seen = Signal(object)        # снимок: кадр, точки, состояние
    changed = Signal(bool)       # включён или выключен
    broke = Signal(str)          # не получилось: причина словами
    panicked = Signal()          # Esc или два кулака
    learned = Signal(bool)       # «запомнить меня» закончилось: получилось или нет
    capture = Signal(str)        # свой жест просит снимок: "shot" весь экран, "snip" область
    scenario = Signal(str)       # свой жест зовёт сценарий HotKey: запускать из главного потока
    dictate = Signal()           # начать или кончить диктовку LOVI
    measured_pinch = Signal(float)   # замер щипка: новый порог или 0 — не вышло
    hand_step = Signal(str)        # «Подстроить под руку»: какую позу показать
    hand_done = Signal(int)        # сколько образцов запомнили
    moded = Signal(str)          # сам сменил «Тачпад» на «Пульт» или обратно

    def __init__(self, host=None, mouse_=None, tracker=None):
        super().__init__()
        self.host, self.tracker = host, tracker
        self.mouse = mouse_
        self.brain = None
        self.on = False
        self.camera = self.session = self.sink = self.worker = self.mover = None
        self.capture.connect(self._capture)
        self.school = None
        self.measure_till, self.samples = 0.0, []
        self.steps, self.shown, self.magnet = [], {}, None
        self.slow_for, self.tried_small = 0, False      # камера отдаёт мало кадров
        self.video = None            # что было впереди в прошлую проверку
        self.dictate.connect(self._dictate)
        self.measured_pinch.connect(self._measured)
        self.borrowed = False        # камеру включили только ради «Запомнить меня»
        self.face_wanted = False     # запомнить, как только камера заработает
        self.monitors = {}           # {сторона: прямоугольник}: 0 главный, -1 левее, 1 правее
        self.veil_off = False        # хозяин сам открыл размытый экран
        self.last_frame = 0.0
        self.given = 0.0
        self.shot = self.preview = None
        self.watching = False
        self.full, self.rate = (0, 0), (0.0, 0.0)
        self.got, self.done, self.measured = 0, 0, 0.0
        self.sound = None
        self.stages, self.probe = latency.Stages(), None
        self.watch = QTimer(self)
        self.watch.setInterval(1000)
        self.watch.timeout.connect(self._silence)
        self.watch.timeout.connect(self.measure)
        self.broke.connect(lambda _: self.stop())
        self.panicked.connect(self.stop)
        self.broke.connect(self._no_camera)
        self.seen.connect(self._keep)
        self.scenario.connect(self._scenario)
        self.watch.timeout.connect(self.follow_window)

    # --- настройки ---
    def settings(self):
        return self.brain.settings if self.brain else settings_of(self.host)

    def set(self, key, value):
        data = settings_of(self.host)
        data[key] = value
        self.apply(key, value)
        if self.host is not None:
            self.host.set_option("visor", data)
        if key == "camera" and self.on:
            self.stop()
            self.start()

    def apply(self, key, value):
        """Поменять на ходу, не сохраняя: пока тянут ползунок."""
        if self.brain:
            self.brain.settings[key] = value
        if key == "gpu":
            tracking.GPU["on"] = bool(value)
        if key == "smooth" and self.mover:
            self.mover.glide.stiff = stiffness(value)

    def _dictate(self):
        service = getattr(self.host, "dictate", None)
        if service is not None:
            service.toggle()

    def measure_pinch(self, seconds=5.0):
        """Замерить щипок под руку. False — Visor выключен, мерить нечем."""
        if not self.on or self.brain is None:
            return False
        self.samples, self.steps = [], []
        self.measure_till = time.monotonic() + seconds
        self.brain.hush = True           # пока меряем, мышь не трогаем
        return True

    def measure_hand(self):
        """Снять образцы поз и щипка. False — Visor выключен, мерить нечем."""
        if not self.on or self.brain is None:
            return False
        self.samples, self.steps, self.shown, self.frames = [], list(STEPS), {}, {}
        self.measure_till = time.monotonic() + STEP_TIME
        self.brain.hush = True
        self.hand_step.emit(self.steps[0])
        return True

    def collect(self, world, points, now):
        """Кадр замера поз. Кончился шаг — следующий; кончились все — запоминаем."""
        name = self.steps[0]
        if world is not None and now >= self.measure_till - STEP_TIME + STEP_SKIP:
            if name == "pinch":
                self.samples.append(gestures.pinches(world)[0])
            else:
                self.shown.setdefault(name, []).append((custom.shape(world), points))
                self.frames.setdefault(name, []).append(posenet.features(world))
        if now < self.measure_till:
            return
        self.steps = self.steps[1:]
        if self.steps:
            self.measure_till = now + STEP_TIME
            return self.hand_step.emit(self.steps[0])
        self.measure_till = 0.0
        mine = {}
        for name, seen in self.shown.items():
            if len(seen) < 6 or name == "idle":
                continue
            local = np.median([s[0][0] for s in seen], axis=0)
            up = np.median([s[0][1] for s in seen], axis=0)
            dots = np.asarray(seen[-1][1], np.float64)
            mine[name] = {"shape": [round(float(v), 4) for v in local.reshape(-1)], "up": [round(float(v), 4) for v in up],
                          "dots": [round(float(v), 4) for v in dots.reshape(-1)]}
        level = gestures.pinch_level([v for v in self.samples if v < .6])
        if mine:
            self.set("mine", mine)
        net = posenet.train(self.frames)
        if net:
            posenet.save(net)
            self.brain.settings["model"] = posenet.Model(net)
        self.hand_done.emit(len(mine) + bool(level) + (len(self.shown.get("idle", ())) >= 6))
        self.measured_pinch.emit(level or 0.0)

    def _measured(self, level):
        if self.brain is not None:
            self.brain.hush = self.borrowed
        if level:
            self.set("pinch", level)

    def follow_window(self, front=None):
        """Видео впереди — «Пульт», ушли с него — как было. Выбранное руками держится, пока окно не сменят."""
        if self.on and self.brain:                          # какой набор своих жестов сейчас в силе
            kept = self.brain.settings.get("custom") or []
            self.brain.settings["app"] = (front or window.front())[1] if custom.apps(kept) else ""
        if not (self.on and self.brain and self.brain.settings.get("auto")) or self.school is not None:
            self.video = None
            return
        title, program = front or window.front()
        if not title and not program:
            return
        video = window.watching(title, program)
        if video == self.video or self.brain.held:
            return
        first, self.video = self.video is None, video
        mode = "media" if video else settings_of(self.host)["mode"]
        if first and not video or mode == self.brain.settings["mode"]:
            return
        if self.mover is not None:
            self.mover.halt(self.brain.let_go())
        self.brain.settings["mode"] = mode
        self.moded.emit(mode)

    # --- свои жесты ---
    def skin_now(self):
        """Самая свежая сетка лица в долях кадра или None: свежее той, что пришла с разобранным кадром."""
        loop = getattr(self.worker, "face_loop", None)
        out = None if loop is None else loop.out
        return None if out is None else out[0]

    def _capture(self, what):
        """Свой жест «снимок»: чёлка прячется (см. overlay), и чуть погодя жмём системные клавиши."""
        QTimer.singleShot(160, self, lambda: self.mover is not None and self.mover.apply([("action", what)], time.monotonic()))

    def programs(self):
        """Запущенные программы с окнами: для них можно завести свой набор жестов."""
        if not window.AVAILABLE:
            return []
        try:
            if sys.platform == "darwin":
                from .. import macwin
                found = macwin.programs()
            else:
                from ..hotkey import system
                found = [name for _, _, name in system.windows()]
        except Exception as error:
            journal.note(error)
            return []
        return [name for name in dict.fromkeys(found) if name and name not in ("lovi", "python", "pythonw", "explorer")]

    def scenarios(self):
        """[(id, название)] сценариев HotKey: ими можно занять свой жест."""
        try:
            from ..hotkey import ready
            return [(one["id"], one["name"]) for one in ready.load() if one.get("steps")]
        except Exception:               # настройки HotKey не прочитались: жесты работают и без них
            return []

    def _scenario(self, ident):
        try:
            from ..hotkey import service
            service.shared(self.host).pressed(ident)
        except Exception as error:      # сценарий не запустился: Visor продолжает
            if self.host is not None:
                self.host.notice(f"Сценарий не запустился: {error}")

    # --- лицо ---
    def enroll(self):
        """Начать запоминать лицо хозяина."""
        if self.worker is not None:
            self.worker.enrolling = enroll.Enrollment(time.monotonic())

    def remember(self):
        """Кнопка «Запомнить меня». Visor выключен: берём камеру только ради лица, без обучения
        рукам и без управления мышью, и потом возвращаем как было."""
        if self.on:
            return self.enroll()
        self.borrowed = self.face_wanted = True
        self.start()

    def enrolling(self):
        """Сколько процентов лица уже запомнено, или None, если запись не идёт."""
        going = self.worker.enrolling if self.worker is not None else None
        if going is not None:
            return going.count()
        return 0 if self.face_wanted else None

    def cancel_enroll(self):
        if self.worker is not None:
            self.worker.enrolling = None
        self._give_back()
        self.borrowed = self.face_wanted = False

    def _give_back(self):
        if self.borrowed:
            self.stop()

    def _no_camera(self, _words):
        self._give_back()
        self.borrowed = self.face_wanted = False

    def forget(self):
        self.set("owner", [])
        self.set("views", [])

    def dismiss_veil(self):
        self.veil_off = True

    def look_screens(self):
        """Какие мониторы где стоят: спрашивать Qt можно только из главного потока."""
        from PySide6.QtGui import QGuiApplication
        primary = QGuiApplication.primaryScreen()
        if primary is None:
            self.monitors = {}
            return
        found = {}
        middle = primary.geometry().center().x()
        for screen in QGuiApplication.screens():
            box = screen.geometry()
            side = 0 if screen == primary else (1 if box.center().x() > middle else -1)
            scale = screen.devicePixelRatio() if sys.platform == "win32" else 1     # мышь Windows считает в пикселях
            found.setdefault(side, (box.x(), box.y(), round(box.width() * scale), round(box.height() * scale)))
        self.monitors = found

    def sides(self):
        return {side for side in self.monitors if side}

    def screen_at(self, side):
        return self.monitors.get(side)

    def lock(self):
        """Ушёл: экран входа. Открыть обратно может только система."""
        try:
            from ..hotkey import system
            system.lock() if system.WINDOWS else system.screen_off()
        except Exception:               # система не дала: не роняем Visor
            journal.note()

    # --- включить и выключить ---
    def start(self):
        if self.on:
            return
        if self.mouse is None:
            self.mouse = mouse.system()
        if not self.mouse.ask():
            self.broke.emit("Разреши LOVI управлять мышью: Настройки → Конфиденциальность → Универсальный доступ")
            return
        try:
            from PySide6.QtCore import QCameraPermission
            from PySide6.QtWidgets import QApplication
            app, need = QApplication.instance(), QCameraPermission()
            status = app.checkPermission(need)
            if status == Qt.PermissionStatus.Undetermined:
                app.requestPermission(need, self, lambda *_: self.start())
                return
            if status == Qt.PermissionStatus.Denied:
                self.broke.emit("Нет доступа к камере: разреши его LOVI в настройках системы")
                return
        except (ImportError, AttributeError):
            pass
        self._open()

    def _open(self):
        from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink
        devices = QMediaDevices.videoInputs()
        if not devices:
            self.broke.emit("Камера не найдена")
            return
        wanted = self.settings()["camera"]
        device = next((c for c in devices if bytes(c.id()).decode("utf-8", "replace") == wanted),
                      QMediaDevices.defaultVideoInput())
        self.camera = QCamera(device, self)
        formats = [f for f in device.videoFormats() if f.resolution().width() >= 600]
        if formats:
            # из равных берём сжатый (MJPEG): несжатые 720p многие камеры по USB отдают медленнее, чем обещают
            self.camera.setCameraFormat(min(formats, key=lambda f: (
                *best(f.resolution().width(), f.resolution().height(), f.maxFrameRate()),
                "jpeg" not in str(f.pixelFormat()).lower())))
        self.camera.errorOccurred.connect(lambda _e, text: self.broke.emit(f"Камера не отвечает: {text}"))
        self.session = QMediaCaptureSession(self)
        self.sink = QVideoSink(self)
        self.session.setCamera(self.camera)
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._grab)
        self.run()
        self.camera.start()

    def run(self):
        """Всё, кроме камеры: мозг и поток. Отдельно, чтобы проверять без камеры."""
        self.video, self.measure_till = None, 0.0
        self.brain = gestures.Brain(settings_of(self.host), self.mouse.screen())
        self.brain.settings["model"] = posenet.load()
        tracking.GPU["on"] = self.brain.settings["gpu"]
        self.stages = latency.Stages()
        self.mover = Mover(self.mouse, stiffness(self.brain.settings["smooth"]))
        self.mover.start()
        self.magnet = magnet.Magnet(self.brain, self.mover.target)
        self.magnet.start()
        self.veil_off = False
        self.look_screens()
        self.worker = Worker(self)
        if self.borrowed:
            self.brain.hush = True      # лицо запоминаем, рука пока ничего не делает
        self.worker.start()
        self.on = True
        if self.face_wanted:
            self.face_wanted = False
            self.enroll()
        self.last_frame = time.monotonic()
        self.watch.start()
        self.changed.emit(True)

    def stop(self):
        was, self.on = self.on, False
        self.borrowed = self.face_wanted = False
        self.watch.stop()
        if self.camera is not None:
            self.sink.videoFrameChanged.disconnect(self._grab)
            self.camera.stop()
            for item in (self.camera, self.session, self.sink):
                item.deleteLater()
            self.camera = self.session = self.sink = None
        if self.worker is not None:
            self.worker.stop()
            if self.worker.is_alive() and threading.current_thread() is not self.worker:
                self.worker.join(1.5)
            self.worker = None
        if self.mover is not None:
            self.mover.stop()
            self.mover = None
        if self.mouse is not None:
            self.mouse.release()
        if getattr(self, "magnet", None) is not None:
            self.magnet.stop()
            self.magnet = None
        self.brain, self.shot, self.school, self.preview = None, None, None, None
        self.full, self.rate, self.measured = (0, 0), (0.0, 0.0), 0.0
        self.slow_for, self.tried_small = 0, False
        self.steps, self.measure_till, self.probe = [], 0.0, None
        if was:
            self.changed.emit(False)

    def practise(self, school):
        """Обучение: school с полями size (ширина, высота) и at (где учебный курсор) или None — вернуть мышь."""
        self.school = school
        if self.brain is None:
            return
        held = self.brain.let_go()
        self.brain.screen = (0, 0, *school.size) if school is not None else self.mouse.screen()
        self.mover.halt(held)

    def toggle_sound(self):
        """«Тсс»: выключить или вернуть звук компьютера. Возвращает, выключен ли он теперь."""
        try:
            from ..hotkey import system
            return system.set_mute(None)
        except Exception:               # динамиков нет или система не дала
            return None

    def _silence(self):
        if self.on:
            self.look_screens()          # монитор могли подключить на ходу
        if self.on and time.monotonic() - self.last_frame > SILENT:
            self.broke.emit("Камера молчит. Возможно, её занял созвон или другая программа")

    def _grab(self, frame):
        now = time.monotonic()
        self.last_frame = now
        self.got += 1
        worker = self.worker
        if worker is None:
            return
        due = not worker.busy and (self.brain.awake or now - self.given >= DOZE)
        if not due and not self.watching and self.probe is None:          # окна не видно: лишние кадры не разбираем совсем
            return
        image = frame.toImage()
        if image.isNull():
            return
        if self.probe is not None:       # идёт замер задержки: сколько света в кадре
            tiny = image.scaled(16, 9).convertToFormat(QImage.Format_Grayscale8)
            self.probe.seen(now, sum(tiny.pixelColor(x, y).red() for x in range(16) for y in range(9)) / 144)
        self.full = (image.width(), image.height())
        if image.width() > SHOW:
            image = image.scaledToWidth(SHOW, Qt.SmoothTransformation)
        image = image.mirrored(True, False).convertToFormat(QImage.Format_RGB888)
        self.preview = image              # окно показывает каждый кадр камеры, даже пока Visor спит
        if self.watching and worker.face_loop is not None:
            worker.face_loop.give(image)
        if due:
            self.given = now
            worker.give(image.scaledToWidth(WIDE, Qt.SmoothTransformation) if image.width() > WIDE else image)

    # --- замер задержки ---
    def latency_report(self, flash):
        from ..neural import device
        wait, think = self.stages.median()
        camera, done = self.rate
        lag = latency.cursor_lag(stiffness(self.settings()["smooth"]), done)
        on_gpu = any(device.verdicts.get(str(Path(tracking.HERE) / name)) == "gpu" for name in ("palm.onnx", "hand.onnx")) and self.settings()["gpu"]
        return latency.report(flash, wait, think, lag, camera, done, on_gpu)

    def measure(self):
        """Раз в секунду: сколько кадров даёт камера и сколько из них успеваем разобрать."""
        now = time.monotonic()
        span = now - self.measured
        if self.measured and span > .2:
            self.rate = (self.got / span, self.done / span)
        self.measured, self.got, self.done = now, 0, 0
        if self.on and self.camera is not None:
            self.speed_up()

    def speed_up(self):
        """Камера несколько секунд отдаёт мало кадров: один раз пробуем формат поменьше — многие камеры на нём
        быстрее. Если дело в темноте, не поможет, и об этом надо сказать прямо."""
        camera = self.rate[0]
        self.slow_for = self.slow_for + 1 if 0 < camera < SLOW else 0
        if self.slow_for < 4:
            return
        if not self.tried_small:
            self.tried_small, self.slow_for = True, 0
            small = [f for f in self.camera.cameraDevice().videoFormats()
                     if f.resolution().width() >= 600 and f.maxFrameRate() >= 29]
            if small:
                pick = min(small, key=lambda f: (f.resolution().width() * f.resolution().height(),
                                                 "jpeg" not in str(f.pixelFormat()).lower()))
                if pick.resolution() != self.camera.cameraFormat().resolution():
                    self.camera.stop()
                    self.camera.setCameraFormat(pick)
                    self.camera.start()

    def slow_note(self):
        """Что сказать, если камера так и осталась медленной."""
        if self.tried_small and self.slow_for >= 4:
            return f"Камера даёт {round(self.rate[0])} кадров: добавь света, иначе курсор идёт рывками"
        return ""

    def _keep(self, shot):
        if not self.on:
            return
        self.done += 1
        self.shot = shot
        if shot.get("enrolled"):
            self.set("owner", shot["enrolled"])
            self.set("views", shot.get("views") or [])
            self.learned.emit(True)
        elif shot.get("enroll_failed"):
            self.learned.emit(False)
        if self.borrowed and (shot.get("enrolled") or shot.get("enroll_failed")):
            QTimer.singleShot(2200, self._give_back)      # чёлка успевает сказать «это ты»
        if shot["click"] and self.settings()["sound"]:
            self._tick()

    def _tick(self):
        try:
            if self.sound is None:
                from PySide6.QtMultimedia import QSoundEffect
                path = Path(tempfile.gettempdir()) / "lovi-visor-tick.wav"
                with wave.open(str(path), "wb") as file:
                    file.setparams((1, 2, 22050, 0, "NONE", ""))
                    file.writeframes(b"".join(struct.pack("<h", int(5000 * math.sin(i * .9) * math.exp(-i / 60)))
                                              for i in range(330)))
                self.sound = QSoundEffect(self)
                self.sound.setSource(QUrl.fromLocalFile(str(path)))
            self.sound.play()
        except (ImportError, OSError):
            pass


_shared = None


def shared(host=None):
    global _shared
    if _shared is None:
        _shared = Engine(host)
    elif host is not None:
        _shared.host = host
    return _shared
