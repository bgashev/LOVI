"""Служба «Моих устройств»: кто есть, что делает, поручения туда и оттуда.

Сервер почти не нужен: один запрос при запуске и раз в полчаса, соединение только если компьютеров больше
одного, проценты идут лишь пока на экран смотрят. Соседи по домашней сети говорят напрямую."""
import http.client
import os
import secrets
import socket
import sys
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication

from .. import nearby
from ..account import api, later, session
from . import catalog
from .wire import Line, Seal

ROUND = 30 * 60_000        # как часто отмечаемся
LOST = 5 * 60_000          # если соединения нет: проверяем поручения
WATCH = 45.0               # столько рассказываем о себе после последнего взгляда
NEAR, FAR = 3.0, 15.0      # поправки: по домашней сети и через сервер
PATIENCE = 7_000           # ждём ответа на поручение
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
        pass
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


class Device:
    def __init__(self, ident, name="Компьютер", kind="pc"):
        self.id, self.name, self.kind, self.os = ident, name, kind, ""
        self.me, self.on, self.sleep, self.control = False, False, False, False
        self.seen = 0.0            # когда был, секунды эпохи
        self.jobs, self.plans = [], []
        self.bye, self.after, self.mute = 0.0, False, False
        self.mac, self.heard = "", 0.0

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
        if said.get("mac"):
            self.mac = str(said["mac"])[:12]

    def share(self):
        return sum(j.share() for j in self.jobs) / len(self.jobs) if self.jobs else 0.0

    def left(self):
        return max(0.0, self.bye - time.monotonic()) if self.bye else 0.0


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
        self.watched, self.watched_near, self.last_said, self.last_sign = 0.0, False, 0.0, None
        self.view = ""               # на кого смотрим сейчас
        self.after = False
        self.muted = False
        self.runs, self.owners, self.firsts, self.steps = {}, {}, {}, {}
        self.round = QTimer(self)
        self.round.timeout.connect(self.hello)
        self.pulse = QTimer(self)
        self.pulse.setInterval(1000)
        self.pulse.timeout.connect(self.tick)
        self.look = QTimer(self)
        self.look.setInterval(30_000)
        self.look.timeout.connect(self.peek)
        self.over = False

    # --- кто я --------------------------------------------------------------------
    @property
    def ident(self):
        ident = self.host.settings.get("nearby_id")
        if not ident:
            ident = secrets.token_hex(8)
            self.host.set_option("nearby_id", ident)
        return ident

    def name(self):
        return (str(self.host.settings.get("device_name") or "").strip() or self.host.radar.name() or "Компьютер")[:40]

    @property
    def control(self):
        return bool(self.host.settings.get("device_control", False))

    def allow(self, on):
        """Разрешить управлять этим компьютером. Включает только человек, сидящий за ним."""
        self.host.set_option("device_control", bool(on))
        self.hello()
        self.tell()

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
            self.round.start(ROUND)
            self.hello()

    def hello(self):
        if self.over or self.busy or not session.signed_in():
            if not session.signed_in():
                self.forget_all()
            return
        self.busy = True
        said = {"p_id": self.ident, "p_name": self.name(), "p_kind": self.kind(), "p_os": nearby.system(), "p_control": self.control}
        later.run(self, lambda: api.call("POST", "/rest/v1/rpc/lovi_hello", said, session.token()), self.met)

    def kind(self):
        if not hasattr(self, "_kind"):
            self._kind = "lap" if laptop() else "pc"
        return self._kind

    def met(self, answer, error):
        self.busy = False
        if error or not isinstance(answer, dict) or not answer.get("secret"):
            return
        if self.seal is None or self.seal.secret != answer["secret"]:
            self.seal = Seal(answer["secret"])
            self.seal.secret = answer["secret"]
        fresh, macs = {}, self.host.settings.get("devices_mac") or {}
        for row in answer.get("devices") or []:
            d = self.devices.get(row["id"]) or Device(row["id"])
            d.name, d.kind, d.os, d.me = str(row["name"])[:40], row["kind"], row["os"], row["id"] == self.ident
            d.mac = d.mac or macs.get(d.id, "")
            if not d.on:
                d.control, d.seen = bool(row["control"]), time.time() - float(row["ago"] or 0)
            d.on = d.on or d.me
            fresh[d.id] = d
        self.devices = fresh
        for errand in answer.get("errands") or []:
            said = self.seal.open(errand.get("body"), late=True)
            if said and said.get("t") == "do":
                self.obey(said)
        self.connect_line()
        self.changed.emit()

    def connect_line(self):
        """Соединение нужно, только если есть с кем говорить и он не сидит в той же комнате."""
        far = [d for d in self.others() if time.time() - d.seen < RECENT and not self.near(d.id)]
        if far and self.seal:
            self.line.open(self.seal.room)
        elif self.line.wanted and not self.view:
            self.line.close()

    def lined(self, up):
        self.round.start(ROUND if up or not self.others() else LOST)
        if up:
            self.say({"t": "who"})
        else:
            for d in self.others():
                if not self.near(d.id):
                    d.on = False
            self.changed.emit()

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
            if kind in ("who", "state", "watch"):
                self.hello()                      # новый компьютер: перечитаем список
            return
        if kind in ("who", "watch"):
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
        elif kind == "bye":
            d.on, d.sleep, d.jobs, d.bye, d.seen = False, bool(said.get("sleep")), [], 0.0, time.time()
            self.changed.emit()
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

    # --- что рассказываем о себе -----------------------------------------------------
    def tasks(self):
        """Дела этого компьютера: [ключ, вид, название, доля, секунд осталось]."""
        from .. import taskdock
        now, found = time.monotonic(), []
        for job, _ in taskdock.collect(self.host):
            kind = {"loader": "vid", "viewtorrent": "tor"}.get(job.icon, "job")
            found.append([str(abs(hash(job.key)))[:16], kind, job.name, max(0.0, min(1.0, float(job.share or 0))), job.cancel])
        hotkey = getattr(self.host, "hotkey", None)
        for name, context in list(getattr(hotkey, "running", {}).items()):
            kind, title = self.runs.get(name, ("hk", context.plan.get("name") or "Сценарий"))
            step, share = self.steps.get(name, (0, 0.0))
            found.append([name[:40], kind, title, min(1.0, (step + share) / max(1, len(context.plan["steps"]))), lambda name=name: hotkey.halt(name)])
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
        said = {"t": "state", "jobs": [r[:5] for r in self.tasks()], "bye": round(clock.left()) if going else 0, "after": self.after, "mute": self.muted, "ctl": self.control}
        if full:
            hotkey = getattr(self.host, "hotkey", None)
            said["hk"] = [[one["id"], one["name"]] for one in (hotkey.all if hotkey else [])[:6]] if self.control else []
            said["mac"] = hardware()
        return said

    def tell(self, to=None, full=False):
        if self.seal is None or not self.others():
            return
        said = self.state(full)
        self.last_said, self.last_sign = time.monotonic(), self.sign(said)
        self.say(said, to)

    @staticmethod
    def sign(said):
        """Что считать переменой: состав дел и отбой, но не проценты."""
        return [j[0] for j in said["jobs"]], bool(said["bye"]), said["after"], said["mute"], said["ctl"]

    def tick(self):
        now = time.monotonic()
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
        pace = NEAR if self.watched_near else FAR
        if now - self.last_said >= pace or (self.sign(said) != self.last_sign and now - self.last_said > 1.5):
            self.last_said, self.last_sign = now, self.sign(said)
            self.say(said)

    beats = 0

    def tick_count(self, every):
        self.beats += 1
        return self.beats % every == 0

    # --- смотрим на другой компьютер ---------------------------------------------------
    def watch(self, ident):
        """Открыли экран компьютера; пустая строка — закрыли."""
        self.view = ident
        if ident and ident != self.ident:
            self.connect_line()
            self.peek()
            self.look.start()
        else:
            self.look.stop()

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
        if not d.control:
            raise catalog.Wrong(f"Разреши управление на «{d.name}»: там открой «Мои устройства» и включи его")
        if key in catalog.GIVE:
            value = catalog.check(key, str(value or ""))
        errand = {"t": "do", "id": secrets.token_hex(10), "do": key, "with": value}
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
        if not ident or ident in self.done_ids:
            return True, ""
        self.done_ids.append(ident)
        self.host.set_option("devices_done", list(self.done_ids))
        try:
            return True, self.do(ident, key, value, said.get("from")) or ""
        except catalog.Wrong as problem:
            return False, f"«{here}»: {problem}"
        except Exception as problem:
            return False, f"«{here}»: не вышло, {str(problem)[:80] or type(problem).__name__}"

    def do(self, ident, key, value, owner=None):
        from ..timer import engine as timer
        here = self.name()
        if key in catalog.GIVE:
            value = catalog.check(key, str(value or ""))
            if key == "web":
                QDesktopServices.openUrl(QUrl(value))
                return f"Открыл на «{here}»"
            if key == "buf":
                QGuiApplication.clipboard().setText(value)
                return f"Лежит в буфере на «{here}»"
            if key == "msg":
                self.note(value)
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
        return ""

    def ran(self, name, line, good):
        if self.runs.pop(name, None) is None:
            return
        self.steps.pop(name, None)
        if not good:
            self.say({"t": "got", "id": "", "ok": False, "line": f"«{self.name()}»: {line}"}, to=self.owners.get(name))
        self.owners.pop(name, None)

    def torrent(self, link):
        from ..torrent import engine
        torrents = self.host.start_torrents()
        if torrents is None:
            raise catalog.Wrong("торренты там не работают")
        try:
            torrents.engine.add(engine.parse(link), torrents.save_folder())
        except ValueError as problem:
            raise catalog.Wrong(str(problem)) from None
        torrents.refresh()
        return ""

    def note(self, text):
        from .note import Note
        self.paper = Note(text, self.host)
        self.paper.appear()

    def shutdown(self):
        if self.over:
            return
        self.say({"t": "bye"})
        self.over = True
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
