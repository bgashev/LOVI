"""Связка сети с программой: живёт, пока открыта LOVI, показывает уведомления."""
import os
import socket

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import QObject, Signal

from .. import store
from . import engine as net
from .prefs import on


class Hub(QObject):
    happened = Signal(str, str, object)   # из сетевых потоков в главный

    def __init__(self, host, engine=None):
        super().__init__(host if isinstance(host, QObject) else None)
        self.host = host
        self.toast = None
        self.watching = None      # id открытой на экране переписки
        self.codes = lambda pid, code: None
        settings = host.settings
        name = str(settings.get("user_name") or "").strip() or socket.gethostname()
        self.engine = engine or net.Engine(
            name, os.path.join(settings["folder"], "Messenger"), store.data_dir() / "chat.key",
            verified=settings.get("chat_verified") or (),
            keep=lambda ids: self.happened.emit("keep", "", ids),
            known=settings.get("chat_known"), ips=settings.get("chat_ips") or (),
            remember=lambda known: self.happened.emit("known", "", known),
            emit=lambda what, pid, value: self.happened.emit(what, pid, value))
        self.island = None
        self.happened.connect(self.here)
        self.apply()

    def apply(self):
        """Настройки приватности и имя — в сеть."""
        settings, engine = self.host.settings, self.engine
        engine.receipts, engine.shows_typing = on(settings, "receipts"), on(settings, "typing")
        engine.autofile = on(settings, "autofile")
        engine.name = str(settings.get("chat_name") or "").strip()[:40] or engine.name

    def book(self, pid, message):
        """Чей файл лежит в папке переписки: для «Памяти», переживает перезапуск."""
        path, peer = message.get("path"), self.engine.chat(pid)
        if not path or not peer or os.path.dirname(os.path.abspath(path)) != os.path.abspath(self.engine.folder):
            return
        ledger = dict(self.host.settings.get("chat_ledger") or {})
        name = os.path.basename(path)
        if ledger.get(name) != peer.name:
            ledger[name] = peer.name
            while len(ledger) > 2000:
                del ledger[next(iter(ledger))]
            self.host.set_option("chat_ledger", ledger)

    def here(self, what, pid, value):
        if what in ("message", "changed") and value:
            self.book(pid, value)
        if what == "keep":
            self.host.set_option("chat_verified", value)
        elif what == "known":
            self.host.set_option("chat_known", value)
        elif what == "verify":
            peer = self.engine.peers.get(pid)
            if peer:
                self.open(pid)
                self.codes(pid, value)
        elif what == "history_ask":
            self.open(pid)                        # вопрос должен быть перед глазами
        elif what == "message" and pid != self.watching:
            self.show_island(pid, value)
            if not value.get("quiet") and not self.looking():
                self.notify(pid, value)
        elif what == "people" and self.island:
            self.island.refresh()
        elif what == "nudge" and getattr(getattr(self.host, "tools", None), "pages", {}).get("chat") is None:
            self.notify(pid, {"kind": "knock"})       # окно чата ещё не открывали

    def looking(self):
        """Окно LOVI перед глазами: хватит островка, всплывать над экраном незачем."""
        return self.host.isVisible() and self.host.isActiveWindow()

    def words(self, message):
        from .view import brief
        if message["kind"] == "knock":
            return "Тук-тук! Тебя зовут"
        if message.get("side") == "key":
            return "Новый ключ: сверь значки"
        if message["kind"] == "notice":
            return f"Обнови LOVI, чтобы открыть «{message['text']}»"
        if not on(self.host.settings, "preview"):
            return "Новое сообщение"
        line, who = brief(message), message.get("who")
        return f"{who}: {line}" if who and not line.startswith(who) else line

    def show_island(self, pid, message):
        peer = self.engine.chat(pid)
        if not peer or not isinstance(self.host, QWidget):
            return
        if self.island is None:
            from .island import Island
            self.island = Island(self.host, self)
        quiet = message.get("quiet") or not on(self.host.settings, "notify") or pid in (self.host.settings.get("chat_muted") or ())
        if quiet:
            self.island.refresh()
        else:
            self.island.tell(pid, peer.name, self.words(message))

    def notify(self, pid, message):
        peer = self.engine.chat(pid)
        if not peer or not on(self.host.settings, "notify") or pid in (self.host.settings.get("chat_muted") or ()):
            return
        from .toast import Toast
        if self.toast is None:
            self.toast = Toast()
        line = self.words(message)
        self.toast.tell(peer.name, line, lambda: self.open(pid))

    def open(self, pid):
        """Показать окно и переписку с этим компьютером."""
        self.host.wake()
        self.host.open_target("chat")
        page = self.host.tools.screen("chat")
        page.pick(pid)

    def shutdown(self):
        if self.toast:
            self.toast.hide()
        self.engine.stop()


def shared(host):
    hub = getattr(host, "chat_hub", None)
    if hub is None:
        hub = host.chat_hub = Hub(host)
    try:
        hub.engine.start()
    except OSError:
        pass
    return hub


def wake(host):
    return shared(host)
