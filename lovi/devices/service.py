"""Служба «Удалённого управления»: кто есть, что делает, поручения туда и оттуда.

Сервер почти не нужен. С одним компьютером это запрос при запуске и раз в 12 часов. С несколькими соединение
держит только тот, кем разрешили управлять, и тот, у кого открыт экран. Проценты каждый дорисовывает сам, по
сети идут лишь поправки, когда расчёт разошёлся с делом. Соседи по домашней сети говорят напрямую."""
import hashlib
import http.client
import json
import os
import secrets
import socket
import sys
import threading
import time
from collections import deque

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication

from .. import __version__, nearby, store
from ..account import api, later, session
from . import catalog
from .wire import Line, Seal
from .. import journal

HOUR = 3600_000
ALONE, HOPING, SEVERAL = 12 * HOUR, HOUR, 2 * HOUR      # как часто отмечаемся: один; один, но ждёт гостей; несколько
LOST = 15 * 60_000         # соединения нет, а нами могут управлять: проверяем поручения
WATCH = 200.0              # столько рассказываем о себе после последнего взгляда
RENEW = 150_000            # смотрящий напоминает о себе
NEAR, FAR = 3.0, 6.0       # чаще этого поправок не шлём
SILENCE = 60.0             # а реже — тоже: смотрящий должен знать, что мы живы
DRIFT = .03                # на столько расчёт смотрящего может ошибаться
LINGER = 20_000            # экран закрыли: соединение ещё чуть живёт, вдруг вернутся
PATIENCE = 7_000           # ждём ответа на поручение
KEEP = 8                   # строк истории
ASKS = {"0": 0, "15": 15 * 60, "x": 0}     # когда спрашивать PIN снова
RECENT = 60 * 24 * 3600    # давно забытые компьютеры соединения не стоят


def laptop():
    try:
        if sys.platform == "win32":
            import ctypes
            state = (ctypes.c_ubyte * 12)()
            return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(state))) and state[1] not in (128, 255)
        if sys.platform == "darwin":
            import subprocess
            return b"Book" in subprocess.run(["sysctl", "-n", "hw.model"], capture_output=True, timeout=5).stdout
    except Exception:
        journal.note()
    return False


def hardware():
    """Адрес сетевой карты, чтобы сосед мог разбудить этот компьютер."""
    import uuid
    number = uuid.getnode()
    return "" if number >> 40 & 1 else f"{number:012x}"


def knock(mac):
    """«Волшебный пакет» в домашнюю сеть."""
    try:
        packet = b"\xff" * 6 + bytes.fromhex(mac) * 16
        if len(packet) != 102:
            return
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as out:
            out.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            for port in (9, 7):
                out.sendto(packet, ("255.255.255.255", port))
    except (OSError, ValueError):
        pass


def word(kind, system):
    """Каким словом назвать компьютер: просто устройство. Имя хозяина и сетевое имя никуда не уходят."""
    if system == "macOS":
        return "MacBook" if kind == "lap" else "Mac"
    return "Ноутбук" if kind == "lap" else "Компьютер"


def tell_apart(devices):
    """Два ноутбука — «Ноутбук» и «Ноутбук 2». Номер не скачет: порядок по постоянному знаку устройства."""
    seen = {}
    for d in sorted(devices, key=lambda d: d.id):
        seen[d.name] = seen.get(d.name, 0) + 1
        if seen[d.name] > 1:
            d.name = f"{d.name} {seen[d.name]}"


class Power(QAbstractNativeEventFilter):
    """Windows: сон, пробуждение и выключение. Без этого выключенный компьютер ещё два часа числился «в сети»."""

    def __init__(self, service):
        super().__init__()
        self.service = service

    def nativeEventFilter(self, kind, message):
        if bytes(kind) == b"windows_generic_MSG":
            from ctypes import wintypes
            one = wintypes.MSG.from_address(int(message))
            if one.message in (0x16, 0x218):
                self.heard(one.message, one.wParam or 0)
        return False, 0

    def heard(self, message, what):
        ending, power = message == 0x16, message == 0x218        # WM_ENDSESSION, WM_POWERBROADCAST
        if power and what == 4 or ending and what:               # засыпаем или выключаемся
            self.service.asleep()
        elif power and what in (7, 0x12) or ending:              # проснулись или выключение отменили
            self.service.awake()


class Device:
    def __init__(self, ident, name="Компьютер", kind="pc"):
        self.id, self.name, self.kind, self.os = ident, name, kind, ""
        self.me, self.on, self.sleep, self.control = False, False, False, False
        self.seen = 0.0            # когда был, секунды эпохи
        self.jobs, self.plans = [], []
        self.bye, self.after, self.mute = 0.0, False, False
        self.mac, self.heard = "", 0.0
        self.version, self.fresh = "", ""       # что стоит и что вышло
        self.stage, self.stage_share = "", 0.0  # обновление: load, wait, install или пусто
        self.back_by = 0.0                      # перезапускается и вот-вот вернётся
        self.finished = []
        self.past = []                          # сделанное: {id, k, f, at, ok, why}
        self.mail_on = False                    # по записи в базе он включён

    def hear(self, said):
        """Рассказ компьютера о себе."""
        now = time.monotonic()
        self.on, self.sleep, self.heard, self.seen = True, False, now, time.time()
        self.jobs = [Task(str(j[0])[:40], str(j[1])[:12], str(j[2])[:80], j[3], j[4], now) for j in said.get("jobs", [])[:12]]
        left = float(said.get("bye") or 0)
        self.bye = now + left if left > 0 else 0.0
        self.after, self.mute, self.control = bool(said.get("after")), bool(said.get("mute")), bool(said.get("ctl"))
        if isinstance(said.get("hk"), list):
            self.plans = [(str(a)[:40], str(b)[:40]) for a, b in said["hk"][:6]]
        self.finished = [str(k)[:40] for k in said.get("fin", [])[:8]]
        self.version, self.back_by = str(said.get("ver") or "")[:16], 0.0
        stage, share, fresh = (said.get("up") or ["", 0, ""])[:3]
        self.stage, self.stage_share, self.fresh = str(stage)[:8], max(0.0, min(1.0, float(share or 0))), str(fresh or "")[:16]
        if isinstance(said.get("past"), list):
            self.past = [row for row in map(old, said["past"][:KEEP]) if row]
        if said.get("mac"):
            self.mac = str(said["mac"])[:12]

    def returning(self):
        """Ушёл перезапуститься после обновления."""
        return time.monotonic() < self.back_by

    def share(self):
        return sum(j.share() for j in self.jobs) / len(self.jobs) if self.jobs else 0.0

    def left(self):
        return max(0.0, self.bye - time.monotonic()) if self.bye else 0.0


def old(row):
    """Строка истории из сети: только то, что умеем показать."""
    try:
        return {"id": str(row["id"])[:40], "k": str(row["k"])[:12], "f": str(row["f"])[:80], "at": float(row["at"]), "ok": bool(row["ok"]), "why": str(row.get("why") or "")[:120]}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def tag(key):
    """Короткое имя дела, одинаковое и после перезапуска."""
    return hashlib.md5(repr(key).encode()).hexdigest()[:16]


class Task:
    """Дело на другом компьютере: между поправками проценты дорисовываем сами."""

    def __init__(self, key, kind, title, share, eta, at):
        self.key, self.kind, self.title, self.at = key, kind, title, at
        self.base = max(0.0, min(1.0, float(share or 0)))
        self.eta = float(eta or 0)

    def share(self):
        if self.eta <= 0:
            return self.base
        gone = (time.monotonic() - self.at) / self.eta
        return min(.99, max(self.base, self.base + (1 - self.base) * min(1.0, gone)))


class Service(QObject):
    changed = Signal()
    told = Signal(str)               # строка человеку
    answered = Signal(object)        # из сетевого потока
    touched = Signal(str, str, str, str)      # управляют этим: устройство, что сделали, значок, где видно
    asked = Signal(object, object)   # пришло по домашней сети: (сообщение, адрес)

    def __init__(self, host, line=None):
        super().__init__(host)
        self.host = host
        self.devices, self.seal, self.busy = {}, None, False
        self.line = line or Line(self)
        self.line.got.connect(lambda token: self.take(self.seal and self.seal.open(token), False))
        self.line.up.connect(self.lined)
        self.asked.connect(self.take)
        self.answered.connect(lambda act: act())
        self.waiting, self.done_ids = {}, deque(self.host.settings.get("devices_done") or [], maxlen=80)
        self.watched, self.watched_near, self.last_said, self.last_sign, self.last_jobs = 0.0, False, 0.0, None, {}
        self.glanced = 0.0
        self.view = ""               # на кого смотрим сейчас
        self.after = False
        self.muted = False
        self.runs, self.owners, self.firsts, self.steps, self.flows = {}, {}, {}, {}, {}
        self.round = QTimer(self)
        self.round.timeout.connect(self.hello)
        self.pulse = QTimer(self)
        self.pulse.setInterval(1000)
        self.pulse.timeout.connect(self.tick)
        self.look = QTimer(self)
        self.look.setInterval(RENEW)
        self.look.timeout.connect(self.peek)
        self.over = False
        self.renew, self.renewing = "", False     # кто попросил обновить; уже ставим
        self.known, self.finished = {}, deque(maxlen=6)
        self.gate, self.key, self.key_at = "", "", 0.0       # след ключа с сервера; сам ключ даёт только верный PIN
        self.asked_at = -1e9
        self.past, self.torrents = self.recall()
        self.dozing, self.retries = False, 0
        if sys.platform == "win32":
            self.power = Power(self)
            app = QGuiApplication.instance()
            app.installNativeEventFilter(self.power)
            app.commitDataRequest.connect(lambda _: self.asleep())      # выключают компьютер

    # --- кто я --------------------------------------------------------------------
    @property
    def ident(self):
        ident = self.host.settings.get("nearby_id")
        if not ident:
            ident = secrets.token_hex(8)
            self.host.set_option("nearby_id", ident)
        return ident

    def name(self):
        """Своё название, если человек сам его дал, иначе просто вид устройства."""
        return str(self.host.settings.get("device_name") or "").strip()[:40] or word(self.kind(), nearby.system())

    @property
    def control(self):
        """Можно ли управлять этим компьютером: PIN задан и человек за ним не против."""
        return bool(self.gate) and self.allowed

    @property
    def allowed(self):
        return bool(self.host.settings.get("device_control", True))

    def allow(self, on):
        """Разрешить управлять этим компьютером. Включает только человек, сидящий за ним."""
        self.host.set_option("device_control", bool(on))
        self.tell()                     # пока соединение ещё есть
        self.hello()

    def rename(self, name):
        name = " ".join(name.split())[:40]
        if name:
            self.host.set_option("device_name", name)
            self.hello()

    def order(self):
        """Этот компьютер первым, потом кто на связи, потом кто был недавно."""
        return sorted(self.devices.values(), key=lambda d: (not d.me, not d.on, -d.seen if not d.on else 0, d.name.lower()))

    def others(self):
        return [d for d in self.devices.values() if not d.me]

    # --- сервер --------------------------------------------------------------------
    def wake(self):
        if not self.over:
            self.pulse.start()
            self.round.start(ALONE)
            self.hello()

    def hello(self):
        if self.over or self.dozing or self.busy or not session.signed_in():
            if not session.signed_in():
                self.forget_all()
            return
        self.busy = True
        said = {"p_id": self.ident, "p_name": self.name(), "p_kind": self.kind(), "p_os": nearby.system(), "p_control": self.allowed}
        later.run(self, lambda: api.call("POST", "/rest/v1/rpc/lovi_hello", said, session.token()), self.met)

    def kind(self):
        if not hasattr(self, "_kind"):
            self._kind = "lap" if laptop() else "pc"
        return self._kind

    def met(self, answer, error):
        self.busy = False
        self.asked_at = time.monotonic()
        if error or not isinstance(answer, dict) or not answer.get("secret"):
            if self.retries:                        # после сна сети ещё нет: переспросить
                self.retries -= 1
                QTimer.singleShot(30_000, self, self.hello)
            return
        self.retries = 0
        if self.dozing:                             # ответ опоздал: уже засыпаем
            return self.gone()
        if self.seal is None or self.seal.secret != answer["secret"]:
            self.seal = Seal(answer["secret"])
            self.seal.secret = answer["secret"]
        gate = str(answer.get("gate") or "")
        if gate != self.gate:
            self.gate = gate
            if self.key and self.print_of(self.key) != gate:
                self.key = ""                       # PIN сменили на другом компьютере
        fresh, macs = {}, self.host.settings.get("devices_mac") or {}
        for row in answer.get("devices") or []:
            d = self.devices.get(row["id"]) or Device(row["id"])
            d.name, d.kind, d.os, d.me = str(row["name"])[:40], row["kind"], row["os"], row["id"] == self.ident
            d.mac = d.mac or macs.get(d.id, "")
            if not d.on:
                d.control, d.seen = bool(row["control"]), time.time() - float(row["ago"] or 0)
            d.mail_on = not row.get("off") and float(row["ago"] or 0) < SEVERAL / 1000 + 900
            d.on = d.me or d.on or d.mail_on and not d.sleep
            fresh[d.id] = d
        tell_apart(fresh.values())
        self.devices = fresh
        for errand in answer.get("errands") or []:
            said = self.seal.open(errand.get("body"), late=True)
            if said and said.get("t") == "do":
                self.obey(said)
        self.connect_line()
        self.keys_news(answer.get("keys"))
        self.changed.emit()

    def keys_news(self, rev):
        """Номер общего набора HotKey: пришёл с отметкой или от другого компьютера."""
        hotkey = getattr(self.host, "hotkey", None)
        if hotkey is not None and hotkey.together is not None and isinstance(rev, int):
            hotkey.together.news(rev)

    def far(self):
        """Есть ли с кем говорить через сервер: не давно забытый и не сосед по комнате."""
        return any(time.time() - d.seen < RECENT and not self.near(d.id) for d in self.others())

    def connect_line(self):
        """Соединение нужно тому, кем разрешили управлять, и тому, кто сейчас смотрит на других."""
        looking = bool(self.view and self.view != self.ident) or time.monotonic() - self.glanced < LINGER / 1000
        if self.seal and self.gate and (self.control or looking) and self.far():
            self.line.open(self.seal.room)
        elif self.line.wanted:
            self.line.close()
        self.pace()

    def pace(self):
        """Как часто беспокоить сервер."""
        want = (SEVERAL if self.line.live or not self.control else LOST) if self.far() else HOPING if self.control else ALONE
        if self.others() and want == HOPING:       # остальные рядом, по домашней сети
            want = SEVERAL
        if self.round.interval() != want:
            self.round.start(want)

    def lined(self, up):
        if up:
            self.say({"t": "hi"})
            if self.view and self.view != self.ident:
                self.peek()
            elif time.monotonic() - self.glanced < LINGER / 1000:
                self.say({"t": "who"})
        else:
            for d in self.others():
                if d.on and not self.near(d.id):
                    d.on = d.mail_on and self.asked_at > time.monotonic() - 60
            self.changed.emit()
        self.pace()

    def focus(self):
        """Человек вернулся в окно LOVI: без PIN соединения нет, поэтому тихо переспросить, кто в сети."""
        if not self.gate and self.others() and time.monotonic() - self.asked_at > 600:
            self.hello()

    # --- PIN ----------------------------------------------------------------------------
    @staticmethod
    def print_of(key):
        return hashlib.sha256(key.encode()).hexdigest()

    def unlocked(self):
        """Введён ли PIN и не пора ли спросить снова."""
        limit = ASKS.get(str(self.host.settings.get("remote_ask", "15")), 900)
        if self.key and limit and time.monotonic() - self.key_at > limit:
            self.key = ""
        return bool(self.key) and self.print_of(self.key) == self.gate

    def pin_open(self, code, told):
        """Проверяет сервер. told(верно ли, строка человеку)."""
        def done(answer, error):
            if error:
                return told(False, str(error))
            if answer.get("ok"):
                self.key, self.key_at = answer["key"], time.monotonic()
                self.gate = self.print_of(self.key)
                self.connect_line()
                self.changed.emit()
                return told(True, "")
            from .pin import pause
            told(False, pause(answer["wait"]) if answer.get("wait") else "PIN ещё не создан" if answer.get("none") else f"Не тот PIN. Осталось попыток: {answer.get('left', 0)}")
        later.run(self, lambda: api.call("POST", "/rest/v1/rpc/lovi_pin_open", {"p_pin": code}, session.token()), done)

    def pin_set(self, password, code, told):
        """Новый PIN: сервер примет его только со свежим входом по паролю."""
        email = (session.who() or {}).get("email") or ""

        def work():
            token = api.login(email, password)["access_token"]
            try:
                return api.call("POST", "/rest/v1/rpc/lovi_pin_set", {"p_pin": code}, token)
            finally:
                try:
                    api.logout(token)           # это был вход на минуту, основной не трогаем
                except api.Failure:
                    pass

        def done(answer, error):
            if error:
                return told(False, "Пароль не подходит" if error.code == "invalid_credentials" else str(error))
            self.key, self.key_at = answer["key"], time.monotonic()
            self.gate = self.print_of(self.key)
            self.hello()
            self.changed.emit()
            told(True, "")
        later.run(self, work, done)

    # --- история ---------------------------------------------------------------------------
    def recall(self):
        try:
            saved = json.loads((store.data_dir() / "remote.json").read_text("utf-8"))
            return [row for row in map(old, saved.get("past", [])) if row][:KEEP], {str(k): str(v) for k, v in dict(saved.get("torrents") or {}).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            return [], {}

    def record(self, ident, kind, name, good=True, why=""):
        """Порученное сделано: запомнить здесь и сказать тому, кто просил."""
        row = {"id": ident, "k": kind, "f": name[:80], "at": round(time.time()), "ok": good, "why": why[:120]}
        self.past = [row] + [p for p in self.past if p["id"] != ident][:KEEP - 1]
        self.store_past()
        self.say({"t": "done", "row": row})

    def store_past(self):
        try:
            (store.data_dir() / "remote.json").write_text(json.dumps({"past": self.past, "torrents": self.torrents}, ensure_ascii=False), "utf-8")
        except OSError:
            pass

    def fresh_past(self, d):
        """Готовое, которое человек ещё не убрал с глаз."""
        seen = self.host.settings.get("remote_seen") or []
        return [row for row in d.past if row["id"] not in seen and time.time() - row["at"] < 2 * 86400]

    def dismiss(self, idents):
        self.host.set_option("remote_seen", [*(self.host.settings.get("remote_seen") or []), *idents][-60:])

    def torrents_done(self):
        engine = getattr(self.host, "torrents", None)
        if not self.torrents or engine is None:
            return
        for item in engine.items:
            if item.key in self.torrents and (item.finished or item.error):
                self.torrents.pop(item.key)
                self.record(tag(("torrent", item.key)), "tor", item.name, not item.error, "торрент остановился с ошибкой" if item.error else "")

    def glance(self):
        """Навели на полоску: узнать, кто сейчас на связи. Не чаще раза в минуту."""
        if time.monotonic() - self.glanced < 60 or not self.others():
            return
        self.glanced = time.monotonic()
        self.connect_line()
        self.say({"t": "who"})
        QTimer.singleShot(LINGER + 500, self, self.connect_line)

    def forget_all(self):
        if self.devices:
            self.devices, self.seal = {}, None
            self.line.close()
            self.changed.emit()

    def remove(self, ident):
        """Убрать чужой компьютер из списка."""
        from urllib.parse import quote
        def done(_, error):
            if error:
                return self.told.emit(str(error))
            self.devices.pop(ident, None)
            self.changed.emit()
        later.run(self, lambda: api.call("DELETE", "/rest/v1/lovi_devices?id=eq." + quote(ident), None, session.token()), done)

    def left(self):
        """Вышли из LOVI ID: этого компьютера в списке больше нет (зовётся до выхода, из фона)."""
        try:
            api.call("DELETE", "/rest/v1/lovi_devices?id=eq." + self.ident, None, session.token())
        except api.Failure:
            pass

    # --- разговор --------------------------------------------------------------------
    def near(self, ident):
        """Сосед по домашней сети или None."""
        radar = getattr(self.host.radar, "service", None)
        if radar is None or not radar.running:
            return None
        return next((p for p in radar.peers() if p["id"] == ident), None)

    def say(self, said, to=None):
        """Одному или всем: соседям напрямую, остальным через канал. False — сказать некому."""
        if self.seal is None:
            return False
        said, reached, far = {**said, "from": self.ident}, False, False
        for d in self.others():
            if to not in (None, d.id):
                continue
            peer = self.near(d.id)
            if peer:
                reached = True
                threading.Thread(target=self.direct, args=(peer, self.seal.close({**said, "to": d.id})), daemon=True).start()
            else:
                far = True
        if far and self.line.send(self.seal.close({**said, **({"to": to} if to else {})})):
            reached = True
        return reached

    def direct(self, peer, token):
        try:
            connection = http.client.HTTPConnection(peer["ip"], peer["port"], timeout=5)
            connection.request("POST", "/own", token.encode(), {"X-LOVI": "1"})
            connection.getresponse().read()
            connection.close()
        except (OSError, http.client.HTTPException):
            pass

    def hear_near(self, token):
        """Из потока локального сервера. True — это свой."""
        seal = self.seal
        said = seal.open(token) if seal else None
        if said is None:
            return False
        self.asked.emit(said, True)
        return True

    def take(self, said, near=False):
        if not said or self.over or said.get("from") == self.ident or said.get("to") not in (None, self.ident):
            return
        kind, d = said.get("t"), self.devices.get(said.get("from"))
        if d is None:
            if kind in ("hi", "who", "state", "watch"):
                self.hello()                      # новый компьютер: перечитаем список
            return
        if kind == "hi":
            d.on, d.sleep, d.heard, d.back_by = True, False, time.monotonic(), 0.0
            self.changed.emit()
        elif kind == "rest":
            self.watched = 0.0
        elif kind in ("who", "watch"):
            if kind == "watch":
                self.watched, self.watched_near = time.monotonic() + WATCH, bool(near)
            d.on, d.sleep, d.heard = True, False, time.monotonic()
            self.tell(to=d.id, full=True)
            self.changed.emit()
        elif kind == "state":
            try:
                d.hear(said)
            except (TypeError, ValueError, IndexError):
                return
            if d.mac and (self.host.settings.get("devices_mac") or {}).get(d.id) != d.mac:
                self.host.set_option("devices_mac", {**(self.host.settings.get("devices_mac") or {}), d.id: d.mac})
            self.changed.emit()
        elif kind == "keys":
            self.keys_news(said.get("rev"))
        elif kind == "bye":
            d.on, d.sleep, d.jobs, d.bye, d.seen = False, bool(said.get("sleep")), [], 0.0, time.time()
            d.back_by = time.monotonic() + 120 if said.get("again") else 0.0
            self.changed.emit()
        elif kind == "done":
            row = old(said.get("row"))
            if row:
                d.past = [row] + [p for p in d.past if p["id"] != row["id"]][:KEEP - 1]
                self.changed.emit()
                if self.view != d.id:
                    self.herald(d, row)
        elif kind == "do":
            good, line = self.obey(said)
            self.say({"t": "got", "id": said.get("id"), "ok": good, "line": line}, to=d.id)
            QTimer.singleShot(600, lambda: self.tell(full=True))
        elif kind == "got":
            waiting = self.waiting.pop(said.get("id"), None)
            if (waiting or not said.get("ok")) and said.get("line"):
                self.told.emit(str(said["line"])[:160])
        elif kind == "knock" and self.control:
            knock(str(said.get("mac", ""))[:12])

    def herald(self, d, row):
        """Экран того компьютера закрыт: сказать из трея."""
        tray = getattr(self.host, "tray", None)
        if tray:
            tray.icon.showMessage(f"{d.name}: {'готово' if row['ok'] else 'не вышло'}", row["f"] + (f"\n{row['why']}" if row["why"] else ""), tray.icon.icon(), 6000)

    # --- что рассказываем о себе -----------------------------------------------------
    def tasks(self):
        """Дела этого компьютера: [ключ, вид, название, доля, секунд осталось]."""
        from .. import taskdock
        now, found = time.monotonic(), []
        for job, _ in taskdock.collect(self.host):
            kind = {"loader": "vid", "viewtorrent": "tor"}.get(job.icon, "job")
            self.known[tag(job.key)] = job.outcome
            found.append([tag(job.key), kind, job.name, max(0.0, min(1.0, float(job.share or 0))), job.cancel])
        hotkey = getattr(self.host, "hotkey", None)
        for name, context in list(getattr(hotkey, "running", {}).items()):
            kind, title = self.runs.get(name, ("hk", context.plan.get("name") or "Сценарий"))
            step, share = self.steps.get(name, (0, 0.0))
            found.append([name[:40], kind, title, min(1.0, (step + share) / max(1, len(context.plan["steps"]))), lambda name=name: hotkey.halt(name)])
        now_keys = {row[0] for row in found}
        for key, outcome in list(self.known.items()):       # что закончилось с прошлого раза и чем
            if key not in now_keys:
                del self.known[key]
                if outcome and outcome() == "done":
                    self.finished.append(key)
        rows = []
        for key, kind, title, share, cancel in found[:12]:
            at, base = self.firsts.setdefault(key, (now, share))
            eta = (now - at) / (share - base) * (1 - share) if now - at > 3 and share - base > .01 else 0
            rows.append([key, kind, title, round(share, 3), round(min(eta, 86400)), cancel])
        self.firsts = {k: v for k, v in self.firsts.items() if any(r[0] == k for r in rows)}
        return rows

    def state(self, full=False):
        from ..timer import engine as timer
        clock = timer._shared
        going = clock is not None and clock.running and not clock.waiting and clock.act == "off"
        host = self.host
        fresh = (getattr(host, "release", None) or {}).get("version", "")
        stage = "install" if self.renewing else "load" if fresh and host.stage == "load" else "wait" if fresh and self.renew else ""
        said = {"t": "state", "ver": __version__, "up": [stage, round(getattr(host, "update_share", 0.0), 2) if stage == "load" else 0, fresh], "fin": list(self.finished), "jobs": [r[:5] for r in self.tasks()], "bye": round(clock.left()) if going else 0, "after": self.after, "mute": self.muted, "ctl": self.control}
        if full:
            hotkey = getattr(self.host, "hotkey", None)
            said["hk"] = [[one["id"], one["name"]] for one in (hotkey.all if hotkey else [])[:6]] if self.control else []
            said["mac"], said["past"] = hardware(), self.past
        return said

    def tell(self, to=None, full=False):
        if self.seal is None or not self.others():
            return
        said = self.state(full)
        self.remember(said)
        self.say(said, to)

    def remember(self, said):
        self.last_said, self.last_sign = time.monotonic(), self.sign(said)
        self.last_jobs = {j[0]: Task(*j, self.last_said) for j in said["jobs"]}

    def drifted(self, said):
        """Разошёлся ли с делом расчёт того, кто смотрит. Считаем так же, как он."""
        return any(j[0] in self.last_jobs and abs(self.last_jobs[j[0]].share() - j[3]) > DRIFT for j in said["jobs"]) or bool(said["up"][0])
    @staticmethod
    def sign(said):
        """Что считать переменой: состав дел и отбой, но не проценты."""
        return [j[0] for j in said["jobs"]], bool(said["bye"]), said["after"], said["mute"], said["ctl"], said["up"][0], said["up"][2]

    def tick(self):
        now = time.monotonic()
        self.torrents_done()
        if self.renew:
            self.push_update()
        if self.after and not self.tasks():
            self.after = False
            self.power_off(1)
        me = self.devices.get(self.ident)
        if me is not None and (self.view == self.ident or me.jobs or self.tick_count(5)):
            before = [t.key for t in me.jobs]
            me.hear({**self.state(self.view == self.ident), "mac": ""})
            if [t.key for t in me.jobs] != before:
                self.changed.emit()
        if now > self.watched or not self.others():
            return
        said = self.state()
        quiet = now - self.last_said
        if quiet > SILENCE or quiet > 1.5 and self.sign(said) != self.last_sign or quiet > (NEAR if self.watched_near else FAR) and self.drifted(said):
            self.remember(said)
            self.say(said)

    beats = 0

    def tick_count(self, every):
        self.beats += 1
        return self.beats % every == 0

    # --- смотрим на другой компьютер ---------------------------------------------------
    def watch(self, ident):
        """Открыли экран компьютера; пустая строка — закрыли."""
        before, self.view = self.view, ident
        if not ident and str(self.host.settings.get("remote_ask", "15")) == "0":
            self.key = ""                           # «каждый раз»: ушёл с экрана, и снова под замком
        if before and before not in (ident, self.ident):
            self.say({"t": "rest"}, to=before)
        if ident and ident != self.ident:
            self.connect_line()
            if self.line.live or self.near(ident):
                self.peek()
            self.look.start()
        else:
            self.look.stop()
            QTimer.singleShot(LINGER, self, self.connect_line)

    def peek(self):
        d = self.devices.get(self.view)
        if d is None:
            return
        asked = time.monotonic()
        self.say({"t": "watch"}, to=d.id)

        def silent():
            if d.on and d.heard < asked and self.view == d.id:
                d.on = False
                self.changed.emit()
        QTimer.singleShot(PATIENCE, self, silent)

    # --- поручаем -----------------------------------------------------------------------
    def give(self, ident, key, value=None):
        """Поручить другому компьютеру. Wrong — если просьба не годится."""
        d = self.devices.get(ident)
        if d is None or d.me:
            raise catalog.Wrong("выбери другой компьютер")
        if not self.unlocked():
            raise catalog.Locked("сначала PIN")
        if not d.control:
            raise catalog.Wrong(f"«{d.name}» только показывает себя. Управление включается на нём самом, в настройках LOVI ID")
        self.key_at = time.monotonic()
        if key in catalog.GIVE:
            value = catalog.check(key, str(value or ""))
        errand = {"t": "do", "id": secrets.token_hex(10), "do": key, "with": value, "key": self.key}
        if key in catalog.ACTS:
            if not d.on or not self.say(errand, to=ident):
                raise catalog.Wrong(f"«{d.name}» сейчас не на связи")
            self.hope(errand, d, lambda: self.told.emit(f"«{d.name}» не ответил"))
        elif d.on and self.say(errand, to=ident):
            self.hope(errand, d, lambda: self.leave(d, errand))
        else:
            self.leave(d, errand)
        self.watch_soon(d)
        return errand["id"]

    def watch_soon(self, d):
        if self.view == d.id:
            QTimer.singleShot(1200, self, lambda: self.view == d.id and self.say({"t": "watch"}, to=d.id))

    def hope(self, errand, d, otherwise):
        self.waiting[errand["id"]] = d.id

        def check():
            if self.waiting.pop(errand["id"], None):
                otherwise()
        QTimer.singleShot(PATIENCE, self, check)

    def leave(self, d, errand):
        """Компьютер не отвечает: поручение подождёт его в базе."""
        body = {"id": errand["id"], "device": d.id, "body": self.seal.close({**errand, "from": self.ident, "to": d.id})}

        def done(_, error):
            self.told.emit(f"Не ушло: {error}" if error else f"«{d.name}» сделает, когда включится")
        later.run(self, lambda: api.call("POST", "/rest/v1/lovi_errands", body, session.token(), headers={"Prefer": "return=minimal"}), done)

    def rouse(self, ident):
        """Разбудить: пакет шлём сами и просим всех, кто рядом с ним может быть."""
        d = self.devices.get(ident)
        if d is None or not d.mac:
            raise catalog.Wrong("адрес этого компьютера ещё не известен")
        knock(d.mac)
        self.say({"t": "knock", "mac": d.mac})
        self.told.emit(f"Бужу «{d.name}». Получится, если рядом с ним работает другой компьютер с LOVI")

    # --- исполняем ----------------------------------------------------------------------
    def obey(self, said):
        """Сделать порученное. (вышло ли, строка для того, кто просил)."""
        ident, key, value = str(said.get("id", ""))[:40], said.get("do"), said.get("with")
        here = self.name()
        if not self.control:
            return False, f"На «{here}» управление выключено"
        if self.print_of(str(said.get("key", ""))) != self.gate:
            return False, "PIN сменили, введи новый"
        if not ident or ident in self.done_ids:
            return True, ""
        self.done_ids.append(ident)
        self.host.set_option("devices_done", list(self.done_ids))
        try:
            line = self.do(ident, key, value, said.get("from")) or ""
            self.show_touch(key, value, said.get("from"))
            return True, line
        except catalog.Wrong as problem:
            return False, f"«{here}»: {problem}"
        except Exception as problem:
            return False, f"«{here}»: не вышло, {str(problem)[:80] or type(problem).__name__}"

    def show_touch(self, key, value, owner):
        """Человеку за этим компьютером видно, что с ним делают издалека."""
        from . import edge
        try:
            seen = edge.told(self, key, value)
        except Exception:
            return                          # показать не вышло: само поручение уже выполнено
        if seen:
            self.touched.emit(edge.device(self, owner), *seen)

    def do(self, ident, key, value, owner=None):
        from ..timer import engine as timer
        here = self.name()
        if key in catalog.GIVE:
            value = catalog.check(key, str(value or ""))
            if key == "web":
                QDesktopServices.openUrl(QUrl(value))
                self.record(ident, key, catalog.title(key, value))
                return f"Открыл на «{here}»"
            if key == "buf":
                QGuiApplication.clipboard().setText(value)
                self.record(ident, key, " ".join(value.split()))
                return f"Лежит в буфере на «{here}»"
            if key == "msg":
                self.note(value)
                self.record(ident, key, " ".join(value.split()))
                return f"Записка на экране «{here}»"
            if key == "tor":
                return self.torrent(value)
            return self.run(ident, key, value, owner)
        if key == "hk":
            hotkey = self.hotkeys()
            one = hotkey.find(str(value))
            if one is None:
                raise catalog.Wrong("такого сценария там нет")
            if not hotkey.go(one):
                raise catalog.Wrong("этот сценарий уже идёт")
            return f"«{one['name']}» пошёл"
        if key == "update":
            from .. import appupdate
            if not appupdate.enabled():
                raise catalog.Wrong("обновляется только установленная программа")
            self.renew, self.renew_since = owner or "", time.monotonic()
            if not self.renew:
                self.renew = self.ident
            if not self.host.release:
                self.host.check_release()
            self.push_update()
            return ""
        if key == "set":
            self.power_off(max(1, min(720, int(value))))
            return f"«{here}» выключится через {catalog.span(max(1, min(720, int(value))))}"
        if key == "off":
            self.power_off(1)
            return f"На «{here}» минута на отмену"
        if key == "after":
            self.after = bool(value) and bool(self.tasks())
            if value and not self.after:
                raise catalog.Wrong("сейчас там нет дел")
            return "Доделает и выключится" if self.after else "Не выключится"
        if key == "stop":
            self.after = False
            timer.shared(self.host).cancel()
            return "Выключение отменено"
        if key == "sleep":
            self.say({"t": "bye", "sleep": True})
            QTimer.singleShot(1500, self, lambda: timer.perform("sleep"))
            return f"«{here}» засыпает"
        if key == "lock":
            from ..hotkey import system
            system.lock()
            return f"«{here}» заблокирован"
        if key == "mute":
            from ..hotkey import system
            self.muted = not self.muted
            system.set_mute(self.muted)
            return "Звук выключен" if self.muted else "Звук вернулся"
        if key == "drop":
            for row in self.tasks():
                if row[0] == value and callable(row[5]):
                    row[5]()
                    return "Отменил"
            raise catalog.Wrong("это дело уже закончилось")
        raise catalog.Wrong("эта версия LOVI такого ещё не умеет")

    def push_update(self):
        """Ведёт обновление, о котором попросили издалека: скачать, дождаться конца дел, поставить."""
        host, owner = self.host, self.renew
        if not host.release:
            if time.monotonic() - self.renew_since > 40:
                self.renew = ""
                self.say({"t": "got", "id": "", "ok": False, "line": f"На «{self.name()}» и так свежая версия"}, to=owner)
        elif host.stage == "error" and time.monotonic() - self.renew_since > 3:
            self.renew, self.renewing = "", False
            self.say({"t": "got", "id": "", "ok": False, "line": f"«{self.name()}» не смог обновиться"}, to=owner)
        elif host.stage in ("offer", "error"):
            self.renew_since = time.monotonic()
            host.update_action()
        elif host.stage == "ready" and not self.tasks() and not self.renewing:
            self.renewing = True
            self.tell()
            QTimer.singleShot(1200, self, host.install_update)       # пусть последняя строка уйдёт

    def power_off(self, minutes):
        """Через таймер LOVI: за минуту он сам поднимет окно с кнопкой «Отменить»."""
        from ..timer import engine as timer
        clock = timer.shared(self.host)
        clock.cancel()
        clock.set_minutes(minutes)
        clock.start("off", "in")

    def hotkeys(self):
        from ..hotkey import service as hotkey
        return hotkey.shared(self.host)

    def run(self, ident, key, link, owner=None):
        """Цепочка инструментов LOVI тем же движком, что у HotKey."""
        hotkey = self.hotkeys()
        if not getattr(self, "tied", False):
            self.tied = True
            hotkey.stepped.connect(lambda name, step: self.steps.__setitem__(name, (step, 0.0)))
            hotkey.share.connect(lambda name, share, _: self.steps.__setitem__(name, (self.steps.get(name, (0, 0))[0], max(0.0, min(1.0, share)))))
            hotkey.ended.connect(self.ran)
        name = "own-" + ident
        steps = [dict(step) for step in catalog.GIVE[key].steps]
        self.runs[name], self.owners[name] = (key, catalog.title(key, link)), owner
        hotkey.go({"id": name, "name": catalog.GIVE[key].title, "steps": steps, "on": False, "when": {"kind": "keys", "combo": ""}}, text=link)
        self.flows[name] = hotkey.running.get(name)
        return ""

    def ran(self, name, line, good):
        run, flow = self.runs.pop(name, None), self.flows.pop(name, None)
        self.owners.pop(name, None)
        self.steps.pop(name, None)
        if run is None:
            return
        good = good and line != "Остановлено"
        made = [os.path.basename(p) for p in getattr(flow, "files", None) or []]
        self.record(name[:40], run[0], made[-1] if good and made else run[1], good, "" if good else line)

    def torrent(self, link):
        from ..torrent import engine
        torrents = self.host.start_torrents()
        if torrents is None:
            raise catalog.Wrong("торренты там не работают")
        try:
            self.torrents[torrents.engine.add(engine.parse(link), torrents.save_folder())] = catalog.title("tor", link)
            self.store_past()
        except ValueError as problem:
            raise catalog.Wrong(str(problem)) from None
        torrents.refresh()
        return ""

    def note(self, text):
        from .note import Note
        self.paper = Note(text, self.host)
        self.paper.appear()

    def gone(self):
        """Одна строка на сервере: этот компьютер выключается. Ждём недолго, чтобы успеть до отключения."""
        if not (self.others() and session.signed_in()):
            return

        def tell():
            try:
                api.call("POST", "/rest/v1/rpc/lovi_bye", {"p_id": self.ident}, session.token())
            except api.Failure:
                pass
        last = threading.Thread(target=tell, daemon=True)
        last.start()
        last.join(1.5)

    def asleep(self):
        """Система засыпает или выключается: сказать сейчас, потом будет некогда."""
        if self.over or self.dozing:
            return
        self.dozing = True
        self.say({"t": "bye", "sleep": True})
        self.gone()
        for timer in (self.round, self.pulse, self.look):
            timer.stop()
        if self.line.socket is not None:
            self.line.socket.flush()

    def awake(self):
        if self.over or not self.dozing:
            return
        self.dozing, self.retries = False, 4
        self.pulse.start()
        self.round.start(ALONE)
        QTimer.singleShot(8000, self, self.hello)          # сети после сна нужно время

    def shutdown(self):
        if self.over:
            return
        self.say({"t": "bye", **({"again": True} if self.renewing else {})})
        self.over = True
        self.gone()
        for timer in (self.round, self.pulse, self.look):
            timer.stop()
        if self.line.socket is not None:
            self.line.socket.flush()
        self.line.close()


def shared(host):
    if getattr(host, "devices", None) is None:
        host.devices = Service(host)
    return host.devices


def wake(host):
    from .. import account
    if session.signed_in() and (account.enforced() or os.environ.get("LOVI_DEVICES") == "1"):
        shared(host).wake()
