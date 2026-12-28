"""Телефон без предупреждения «подключение не защищено».

Адрес домашнего компьютера настоящим сертификатом не заверить, поэтому страница камеры открывается с lovi.voob.kz, а данные
идут с телефона прямо на компьютер (WebRTC). На нашей стороне его ведёт спрятанная страница встроенного браузера: она
переливает каналы телефона в тот же приёмник (server.Hub), что и раньше. Нет интернета или что-то не поднялось —
state «off», и код показывает прежний адрес компьютера."""
import json
import os
import re
import secrets
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal

from .. import store
from ..account import api

SITE = "https://lovi.voob.kz/phone/"
KINDS = {"cam": "c", "notes": "n", "scan": "s"}
WAIT = 6500                 # столько ждём, что дорога поднимется, потом показываем прежний адрес


def pairing(kind):
    """Постоянный секрет этого компьютера: адрес на телефоне не меняется, и значок на экране «Домой» работает и завтра.
    Сам по себе он ничего не открывает: каждый телефон компьютер всё равно спрашивает «Разрешить»."""
    path = store.data_dir() / "phonecam" / f"pair-{kind}.txt"
    try:
        kept = path.read_text(encoding="ascii").strip()
        if re.fullmatch(r"[\w-]{16,64}", kept):
            return kept
    except (OSError, UnicodeError):
        pass
    made = secrets.token_urlsafe(16)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            file.write(made)
    except OSError:
        pass                                   # не записали: в этот раз секрет разовый, как раньше
    return made


def signal_url():
    return api.URL.replace("https://", "wss://") + "/realtime/v1/websocket?vsn=1.0.0&apikey=" + api.KEY


def page(config):
    """Спрятанная страница. Отдаёт её сам приёмник, и только этому компьютеру."""
    code = Path(__file__).with_name("pipe.js").read_text(encoding="utf-8")
    return ("<!doctype html><meta charset=utf-8><title>wait</title><script>" + code + "\nLoviPipe.desk(" + json.dumps(config).replace("<", "\\u003c")
            + ", s => document.title = s).catch(() => document.title = 'fail');</script>").encode("utf-8")


class Pipe(QObject):
    """state: wait → ready (код можно показывать) → live (телефон пришёл этой дорогой); off — не вышло."""
    changed = Signal()

    def __init__(self, hub, ips, kind, parent=None, signal=None, site=SITE):
        super().__init__(parent)
        self.state, self.view, self.secret = "wait", None, pairing(kind)
        self.url = f"{site}{KINDS[kind]}/#{self.secret}{hub.accent.lstrip('#')[:6]}"
        self.limit = QTimer(self)
        self.limit.setSingleShot(True)
        self.limit.setInterval(WAIT)
        self.limit.timeout.connect(lambda: self.turn("off") if self.state == "wait" else None)
        try:
            from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
            home = hub.home()
            hub.pipe = page({"secret": self.secret, "ips": ips, "url": signal or signal_url(), "home": home.replace("http://", "ws://")})
            self.profile = QWebEngineProfile(self)                       # без следов на диске
            self.view = QWebEnginePage(self.profile, self)
            self.view.titleChanged.connect(self.said)
            self.view.renderProcessTerminated.connect(lambda *_: self.turn("off"))
            self.view.load(QUrl(home + "pipe"))
            self.limit.start()
        except (ImportError, OSError, RuntimeError):
            self.state = "off"

    def said(self, word):
        if word in ("ready", "live"):
            self.turn(word)
        elif word == "fail":
            self.turn("off")

    def turn(self, state):
        if state != self.state:
            self.state = state
            self.changed.emit()

    def stop(self):
        self.limit.stop()
        self.blockSignals(True)
        view, self.view = self.view, None
        if view is not None:                         # сначала страница, потом её профиль: иначе браузер ругается
            view.deleteLater()
            view.destroyed.connect(self.deleteLater)
        else:
            self.deleteLater()
