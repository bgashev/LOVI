"""Приём камеры и микрофона телефона: https-страница, WebSocket, а если браузер не пускает
WebSocket с самодельным сертификатом (бывает в Safari), то обычные POST по тому же соединению.

Задержка: телефон держит в пути не больше двух кадров (ждёт подтверждения), лишние пропускает;
звук идёт отдельным соединением кусками по ~11 мс."""
import base64
import collections
import hashlib
import json
import secrets
import ssl
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from ..bridge import device_of
from ..touchpad.server import MAGIC, frame

PAGE = Path(__file__).with_name("page.html")
LIMIT = 3 * 1024 * 1024  # самый большой кадр
VIDEO, AUDIO, PHOTO, SPARE = 1, 2, 3, 4      # SPARE — запасной кадр той же серии, идёт перед PHOTO
SILENT = 5.0  # телефон в режиме POST молчит дольше — ушёл

CHOICES = {"mode": ("both", "video", "audio"), "facing": ("user", "environment"),
           "res": ("480", "720", "1080"), "fps": ("15", "30", "60")}
DEFAULTS = {"mode": "both", "facing": "environment", "res": "720", "fps": "30", "quality": 6,
            "noise": True, "echo": False, "auto": True, "zoom": 1.0, "torch": False}


def clean_settings(value, base=DEFAULTS):
    result = dict(base)
    value = value if isinstance(value, dict) else {}
    for name, default in DEFAULTS.items():
        got = value.get(name)
        if name in CHOICES:
            if got in CHOICES[name]:
                result[name] = got
        elif name == "zoom":
            if isinstance(got, (int, float)) and not isinstance(got, bool) and .5 <= got <= 10:
                result[name] = float(got)
        elif isinstance(default, bool):
            if isinstance(got, bool):
                result[name] = got
        elif isinstance(got, (int, float)) and not isinstance(got, bool) and 3 <= got <= 9:
            result[name] = int(got)
    return result


def clean_caps(message):
    """Что телефон разрешает крутить: пределы зума и есть ли фонарик."""
    zoom = message.get("zoom")
    good = (isinstance(zoom, list) and len(zoom) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in zoom)
            and 0 < zoom[0] <= zoom[1] <= 1000)
    return {"zoom": (float(zoom[0]), float(zoom[1])) if good else None,
            "torch": message.get("torch") is True}


def unmask(data, mask):
    """XOR с маской WebSocket средствами numpy: побайтно в Python кадр в 100 КБ не успеть."""
    buffer = np.frombuffer(data, np.uint8)
    return (buffer ^ np.resize(np.frombuffer(mask, np.uint8), buffer.size)).tobytes()


def read_message(stream, limit=LIMIT):
    """(код, данные) одного сообщения. Крупные браузер шлёт частями: собираем их вместе."""
    def exact(count):
        data = stream.read(count)
        if data is None or len(data) < count:
            raise ConnectionError
        return data

    code, parts, total = 0, [], 0
    while True:
        first, second = exact(2)
        size = second & 0x7F
        if size == 126:
            size = struct.unpack("!H", exact(2))[0]
        elif size == 127:
            size = struct.unpack("!Q", exact(8))[0]
        kind = first & 0x0F
        if total + size > limit or not second & 0x80:
            raise ConnectionError
        mask = exact(4)
        data = unmask(exact(size), mask)
        if kind >= 8:               # служебное может вклиниться между частями
            if kind == 8 or not parts:
                return kind, data
            continue
        if bool(parts) == bool(kind):       # продолжение без начала или новое сообщение посреди старого
            raise ConnectionError
        code = kind or code
        parts.append(data)
        total += size
        if first & 0x80:
            return code, b"".join(parts)


class Client:
    def __init__(self, name, key):
        self.name, self.key = name, key
        self.state = "wait"  # wait → ok
        self.outbox = collections.deque(maxlen=20)  # пишет только поток соединения
        self.dropped = False
        self.seen = time.monotonic()

    def send(self, value):
        self.outbox.append(value)

    def drop(self):
        self.dropped = True

    def take(self):
        items = []
        while self.outbox:
            items.append(self.outbox.popleft())
        return items


class Hub:
    """Что пришло с телефона. video(jpeg) и audio(pcm, частота) зовутся из потоков сети."""

    def __init__(self, host="127.0.0.1", settings=None, video=None, audio=None, certificate=None,
                 port=0, page=PAGE, photo=None, heard=None, limit=LIMIT, spare=None):
        """page — какую страницу открыть телефону, photo(jpeg) — крупный снимок, heard(сообщение) —
        слова страницы, которых мы не знаем: ими пользуется сканер нот."""
        self.host = host
        self.page, self.photo, self.spare, self.heard, self.limit = Path(page), photo, spare, heard, limit
        self.words = lambda page: page      # своя надпись на общей странице (сканер нот и просто «Сканер»)
        self.settings = clean_settings(settings or {})
        self.video, self.audio = video, audio
        self.token = secrets.token_urlsafe(9)
        self.accent = "#ff5c39"  # цвет программы: страницу телефона красим им же
        self.lock = threading.RLock()
        self.approved, self.active, self.asking = set(), None, None
        self.changed = 0
        self.caps = clean_caps({})
        self.rate, self.rtt = 48000, 0
        self.battery = None          # (проценты, заряжается); iPhone заряд веб-странице не отдаёт
        self.frames, self.bytes = 0, 0
        self.server = _Server((host, port), _Handler)
        self.server.hub = self
        scheme = "http"
        if certificate:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(*certificate)
            self.server.context = context
            scheme = "https"
        self.port = self.server.server_address[1]
        self.url = f"{scheme}://{host}:{self.port}/{self.token}/"
        self.near, self.pipe = None, b""
        threading.Thread(target=self.server.serve_forever, args=(.2,), daemon=True).start()

    def home(self):
        """Вход для своей же спрятанной страницы (pipe.py): без шифрования, зато виден только этому компьютеру."""
        if self.near is None:
            self.near = _Server(("127.0.0.1", 0), _Handler)
            self.near.hub = self
            threading.Thread(target=self.near.serve_forever, args=(.2,), daemon=True).start()
        return f"http://127.0.0.1:{self.near.server_address[1]}/{self.token}/"

    def tell(self, message):
        """Сказать подключённому телефону. Уйдёт со следующим его кадром."""
        with self.lock:
            if self.active:
                self.active.send(message)

    def answer(self, yes):
        with self.lock:
            client, self.asking = self.asking, None
            if not client:
                return
            if not yes:
                client.send({"t": "no"})
                client.drop()
                return
            self.approved.add(client.key)
            self._take(client)

    def apply(self, settings):
        with self.lock:
            self.settings = clean_settings(settings, self.settings)
            if self.active:
                self.active.send({"t": "settings", "settings": self.settings})

    def kick(self):
        with self.lock:
            if self.active:
                self.approved.discard(self.active.key)
                self.active.send({"t": "no"})
                self.active.drop()
                self.active = None

    def expire(self):
        """Режим POST: соединения «нет», поэтому уход замечаем по тишине."""
        with self.lock:
            for client in (self.active, self.asking):
                if client and time.monotonic() - client.seen > SILENT:
                    self.gone(client)

    def stop(self):
        with self.lock:
            for client in (self.active, self.asking):
                if client:
                    client.send({"t": "off"})
                    client.drop()
            self.active = self.asking = None
        for server in filter(None, (self.near, self.server)):
            server.shutdown()
            server.server_close()

    def _take(self, client):
        if self.active and self.active is not client:
            self.active.send({"t": "busy"})
            self.active.drop()
        if self.active is not client:
            self.caps = clean_caps({})
        self.active = client
        client.state = "ok"
        client.send({"t": "ok", "settings": self.settings})

    def hello(self, client):
        with self.lock:
            if client.key in self.approved:
                return self._take(client)
            if self.asking and self.asking is not client:
                self.asking.drop()
            self.asking = client
            client.send({"t": "wait"})

    def gone(self, client):
        with self.lock:
            if client is self.active:
                self.active, self.battery = None, None
            if client is self.asking:
                self.asking = None

    def allowed(self, key):
        with self.lock:
            return bool(self.active and self.active.key == key)

    def media(self, data):
        """Двоичное сообщение: первый байт — что это."""
        if len(data) < 2:
            return
        kind, body = data[0], data[1:]
        self.bytes += len(body)
        if kind == VIDEO and body[:2] == b"\xff\xd8":
            self.frames += 1
            if self.video:
                self.video(body)
        elif kind == PHOTO and self.photo and body[:2] == b"\xff\xd8":
            self.photo(body)
        elif kind == SPARE and self.spare and body[:2] == b"\xff\xd8":
            self.spare(body)
        elif kind == AUDIO and self.audio and len(body) % 2 == 0:
            self.audio(body, self.rate)

    def text(self, client, message):
        kind = message.get("t")
        if kind == "ping":
            rtt = message.get("rtt")
            if isinstance(rtt, (int, float)) and 0 <= rtt < 10000:
                self.rtt = int(rtt)
            level = message.get("bat")
            if client is self.active and type(level) is int and 0 <= level <= 100:
                self.battery = (level, message.get("ch") is True)
            client.send({"t": "pong"})
        elif kind == "bye":          # телефон сам сказал, что уходит: не ждём тишины
            self.gone(client)
            client.drop()
        elif client is not self.active:
            return
        elif kind == "rate":
            rate = message.get("v")
            if isinstance(rate, int) and 8000 <= rate <= 96000:
                self.rate = rate
        elif kind == "caps":
            self.caps = clean_caps(message)
        elif kind == "set":
            self.settings = clean_settings(message.get("settings"), self.settings)
            self.changed += 1
        elif self.heard:
            self.heard(message)


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    context = None

    def finish_request(self, request, address):
        # шифрование поднимаем уже в потоке соединения, чтобы не тормозить приём новых
        if self.context:
            request.settimeout(15)
            request = self.context.wrap_socket(request, server_side=True)
        try:
            super().finish_request(request, address)
        finally:
            if self.context:
                try:
                    request.close()
                except OSError:
                    pass

    def handle_error(self, request, client_address):
        pass  # телефон, не принявший сертификат, — не ошибка программы


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 20
    disable_nagle_algorithm = True
    agent = ""

    def log_message(self, *_):
        pass

    def reply(self, code, data=b"", kind="text/plain", keep=False):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        if not keep:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(data)

    def parts(self):
        path, _, query = self.path.partition("?")
        pieces = path.split("/")
        hub = self.server.hub
        if len(pieces) < 2 or not secrets.compare_digest(pieces[1].encode(), hub.token.encode()):
            return None, None
        args = dict(item.partition("=")[::2] for item in query.split("&") if item)
        return "/".join(pieces[2:]), args

    def own_page(self):
        origin = self.headers.get("Origin")
        return not origin or origin.split("://", 1)[-1] == self.headers.get("Host")

    def do_GET(self):
        rest, args = self.parts()
        if rest is None:
            return self.reply(404)
        if rest == "" and self.path.split("?")[0].endswith("/"):
            page = self.server.hub.words(self.server.hub.page.read_bytes()).replace(b"__AC__", self.server.hub.accent.encode())
            return self.reply(200, page, "text/html")
        if rest == "pipe" and self.server is self.server.hub.near:
            return self.reply(200, self.server.hub.pipe, "text/html")
        if rest != "ws" or self.headers.get("Upgrade", "").lower() != "websocket":
            return self.reply(404)
        if not self.own_page():
            return self.reply(403)
        accept = base64.b64encode(hashlib.sha1(
            (self.headers.get("Sec-WebSocket-Key", "") + MAGIC).encode()).digest()).decode()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.close_connection = True
        self.agent = unquote(args.get("ua", "")) if self.server is self.server.hub.near else ""       # телефон пришёл прямой дорогой: кто он, сказано в адресе
        self.talk(self.server.hub, args.get("kind") == "audio", args.get("id", "")[:64])

    def new_client(self, key, touch):
        title, _ = device_of(self.agent or self.headers.get("User-Agent", ""), touch)
        return Client(title, key)

    def talk(self, hub, sound, key):
        client = None
        try:
            while True:
                if client and client.outbox:
                    for item in client.take():
                        self.connection.sendall(frame(json.dumps(item).encode()))
                if client and client.dropped:
                    break
                code, data = read_message(self.rfile, hub.limit)
                if code == 8:
                    break
                if code == 2:
                    if sound:  # второе соединение: только звук уже разрешённого телефона
                        if not hub.allowed(key):
                            break
                        if data[:1] == bytes((AUDIO,)):
                            hub.media(data)
                    elif client and client is hub.active:
                        hub.media(data)
                        client.seen = time.monotonic()
                        if data[:1] == bytes((VIDEO,)):
                            client.send({"t": "a"})
                    continue
                if code != 1 or sound:
                    continue
                message = json.loads(data)
                if not isinstance(message, dict):
                    break
                if message.get("t") == "hello" and client is None:
                    client = self.new_client(str(message.get("id", ""))[:64],
                                             message.get("touch") is True)
                    if not client.key:
                        break
                    hub.hello(client)
                elif client:
                    client.seen = time.monotonic()
                    hub.text(client, message)
        except (OSError, ValueError, ConnectionError):
            pass
        finally:
            if client:
                hub.gone(client)

    def do_POST(self):
        hub = self.server.hub
        rest, args = self.parts()
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.reply(411)
        if rest not in ("up", "say") or not self.own_page() or not 0 <= size <= hub.limit:
            return self.reply(404)
        data = self.rfile.read(size)
        key = args.get("id", "")[:64]
        with hub.lock:
            client = next((c for c in (hub.active, hub.asking) if c and c.key == key), None)
        if rest == "up":
            if not hub.allowed(key):
                return self.reply(403)
            hub.media(data)
            if client:
                client.seen = time.monotonic()
            back = client.take() if client and args.get("talk") else {}     # ответы едут сразу, без второй дороги
            return self.reply(200, json.dumps(back).encode(), "application/json", keep=True)
        try:
            message = json.loads(data)
            kind = message.get("t")
        except (ValueError, AttributeError):
            return self.reply(400)
        if client is None and kind == "hello" and key:
            client = self.new_client(key, message.get("touch") is True)
            hub.hello(client)
        elif client:
            client.seen = time.monotonic()
            hub.text(client, message)
        out = client.take() if client else [{"t": "gone"}]
        self.reply(200, json.dumps(out).encode(), "application/json", keep=True)
