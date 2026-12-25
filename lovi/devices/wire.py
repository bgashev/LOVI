"""Тихое соединение между компьютерами одного аккаунта: Supabase Realtime, только короткие зашифрованные строки.

Канал называется хешем общего ключа, содержимое закрыто этим же ключом (Fernet), поэтому ни сервер, ни
посторонний не прочтут ссылок и не подделают команду."""
import base64
import hashlib
import json
import secrets
import time
from collections import deque

from PySide6.QtCore import QObject, QTimer, QUrl, Signal

from ..account import api

BEAT = 45_000              # сервер ждёт минуту; без этого сервер закрывает соединение
WAITS = (5, 20, 60, 180, 600)   # секунд до новой попытки, чем дальше, тем реже
SKEW = 1800                # на сколько могут расходиться часы компьютеров


class Seal:
    def __init__(self, secret):
        from cryptography.fernet import Fernet
        self.box = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"lovi devices:" + secret.encode()).digest()))
        self.room = "lovi-" + hashlib.sha256(b"lovi room:" + secret.encode()).hexdigest()[:40]
        self.seen = deque(maxlen=400)

    def close(self, said):
        said = {**said, "n": secrets.token_hex(6), "at": int(time.time())}
        return self.box.encrypt(json.dumps(said, ensure_ascii=False, separators=(",", ":")).encode()).decode()

    def open(self, token, late=False):
        """Сообщение или None. late — поручение, которое ждало в базе."""
        from cryptography.fernet import InvalidToken
        try:
            said = json.loads(self.box.decrypt(str(token).encode()))
            if not isinstance(said, dict) or said.get("n") in self.seen:
                return None
            if not late and abs(time.time() - said["at"]) > SKEW:
                return None
        except (InvalidToken, ValueError, KeyError, TypeError):
            return None
        self.seen.append(said["n"])
        return said


class Line(QObject):
    """Само соединение. up — канал открыт, got — пришла строка."""
    up = Signal(bool)
    got = Signal(str)

    def __init__(self, parent=None, url=None):
        super().__init__(parent)
        self.url = url or api.URL.replace("https://", "wss://") + "/realtime/v1/websocket?vsn=1.0.0&apikey=" + api.KEY
        self.room, self.live, self.wanted, self.tries, self.ref = "", False, False, 0, 0
        self.socket = None
        self.beat = QTimer(self)
        self.beat.setInterval(BEAT)
        self.beat.timeout.connect(lambda: self.post("phoenix", "heartbeat", {}))
        self.again = QTimer(self)
        self.again.setSingleShot(True)
        self.again.timeout.connect(self.dial)

    def open(self, room):
        if self.wanted and self.room == room:
            return
        self.close()
        self.room, self.wanted, self.tries = room, True, 0
        self.dial()

    def close(self):
        self.wanted = False
        self.again.stop()
        self.beat.stop()
        if self.socket is not None:
            socket, self.socket = self.socket, None
            socket.disconnected.disconnect()
            socket.close()
            socket.deleteLater()
        self.fell()

    def fell(self):
        if self.live:
            self.live = False
            self.up.emit(False)

    def dial(self):
        from PySide6.QtWebSockets import QWebSocket
        if not self.wanted:
            return
        if self.socket is not None:
            self.socket.disconnected.disconnect()
            self.socket.abort()
            self.socket.deleteLater()
        self.socket = QWebSocket(parent=self)
        self.socket.connected.connect(self.join)
        self.socket.disconnected.connect(self.lost)
        self.socket.textMessageReceived.connect(self.read)
        self.socket.errorOccurred.connect(lambda _: self.lost())
        self.socket.open(QUrl(self.url))

    def lost(self):
        self.beat.stop()
        self.fell()
        if self.wanted and not self.again.isActive():
            self.again.start(WAITS[min(self.tries, len(WAITS) - 1)] * 1000)
            self.tries += 1

    def post(self, topic, event, payload):
        if self.socket is None or not self.socket.isValid():
            return False
        self.ref += 1
        said = {"topic": topic, "event": event, "payload": payload, "ref": str(self.ref)}
        if topic != "phoenix":
            said["join_ref"] = "1"
        self.socket.sendTextMessage(json.dumps(said, separators=(",", ":")))
        return True

    def join(self):
        self.ref = 0
        self.beat.start()
        self.post("realtime:" + self.room, "phx_join", {"config": {"broadcast": {"ack": False, "self": False}, "presence": {"key": ""}, "postgres_changes": [], "private": False}})

    def read(self, text):
        try:
            said = json.loads(text)
            event, payload = said.get("event"), said.get("payload") or {}
        except (ValueError, AttributeError):
            return
        if said.get("topic") != "realtime:" + self.room:
            return
        if event == "phx_reply" and said.get("ref") == "1":
            if payload.get("status") == "ok":
                self.tries, self.live = 0, True
                self.up.emit(True)
            else:
                self.socket.close()          # мест нет или канал закрыт: попробуем позже
        elif event in ("phx_error", "phx_close"):
            self.socket.close()
        elif event == "broadcast" and payload.get("event") == "m":
            token = (payload.get("payload") or {}).get("s")
            if isinstance(token, str) and len(token) < 40_000:
                self.got.emit(token)

    def send(self, token):
        return self.live and self.post("realtime:" + self.room, "broadcast", {"type": "broadcast", "event": "m", "payload": {"s": token}})
