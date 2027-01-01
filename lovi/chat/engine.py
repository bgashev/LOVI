"""Сеть «Рядом»: поиск соседей, переписка, файлы. Без Qt.

Переписка живёт только в памяти. Пока LOVI открыта хотя бы у одного из двоих, история цела: вернувшемуся
её присылает оставшийся. Вышли оба — её больше нигде нет. Полученные файлы остаются в папке.

Всё, что случилось, уходит в emit(что, id_собеседника, сообщение) из рабочих потоков.
"""
import base64
import http.client
import json
import os
import queue
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler

from .. import __version__, bridge
from ..nearby import local, system
from . import crypto

PORT = 47655
BEAT, FORGET = 2.0, 7.0
MAX_BODY = 14 * 1024 * 1024
MAX_TEXT = 8000
MAX_VOICE = 5 * 1024 * 1024
MAX_LOG, MAX_PEERS = 2000, 64
CHUNK = 256 * 1024
REACTIONS = ("❤️", "👍", "😂", "🔥", "😮", "👌")
# что умеет эта версия; новую функцию добавляем сюда и в LABELS, старым соседям придёт карточка «обнови»
FEATURES = ("text", "file", "photo", "voice", "react")
LABELS = {"text": "сообщения", "file": "файлы", "photo": "фото", "voice": "голосовые", "react": "реакции"}
PICTURES = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".tif", ".tiff")


class Peer:
    def __init__(self, pid, pub):
        self.id, self.pub, self.once = pid, pub, b""
        self.name, self.os, self.ip, self.port = "", "", "", 0
        self.at = 0.0
        self.log, self.unread, self.seen = [], 0, set()
        self.typing_at = 0.0
        self.told = b""          # разовый ключ, которому уже отдали историю
        self.outbox = None
        self.version, self.can = "", FEATURES
        self.nagged = set()      # о каких нехватках уже сказали
        self.sas = None          # {"promise"|"mine", "theirs"}: идущая сверка

    @property
    def online(self):
        return bool(self.port) and time.monotonic() - self.at < FORGET

    def find(self, mid):
        return next((m for m in self.log if m["id"] == mid), None)


class Engine:
    def __init__(self, name, folder, keyfile, verified=(), keep=lambda ids: None,
                 emit=lambda what, pid, message: None, port=PORT):
        self.name, self.folder, self.port = name[:60] or "Компьютер", folder, port
        self.static = crypto.load(keyfile)
        self.once = crypto.X25519PrivateKey.generate()
        self.pub = crypto.public(self.static)
        self.id = crypto.ident(self.pub)
        self.verified, self.keep, self.emit = set(verified), keep, emit
        self.lock = threading.RLock()
        self.peers = {}
        self.offers = {}         # fid → {path, key, peer}: что мы предложили скачать
        self.server = self.radio = None
        self.stop_flag = threading.Event()

    # --- включение ---
    @property
    def running(self):
        return self.server is not None

    def start(self):
        if self.running:
            return
        self.stop_flag = threading.Event()
        self.server = bridge._Server(("0.0.0.0", 0), _Handler)
        self.server.engine = self
        radio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        radio.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        radio.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            radio.bind(("0.0.0.0", self.port))
        except OSError:
            pass
        radio.settimeout(.5)
        self.radio = radio
        for job in (self.server.serve_forever, self.beacon, self.listen):
            threading.Thread(target=job, daemon=True).start()

    def stop(self):
        if not self.running:
            return
        self.stop_flag.set()
        server, self.server = self.server, None
        server.shutdown()
        server.server_close()
        self.radio.close()

    # --- поиск ---
    def hello(self):
        return json.dumps({"app": "lovi-chat", "v": 1, "name": self.name, "os": system(),
                           "port": self.server.server_address[1], "key": self.pub.hex(),
                           "once": crypto.public(self.once).hex(), "ver": __version__, "can": list(FEATURES)}).encode()

    def beacon(self):
        radio, flag = self.radio, self.stop_flag
        while not flag.is_set():
            targets = {"255.255.255.255"}
            targets |= {ip.rsplit(".", 1)[0] + ".255" for ip in bridge.addresses()}
            for target in targets:
                try:
                    radio.sendto(self.hello(), (target, self.port))
                except (OSError, AttributeError):
                    pass
            flag.wait(BEAT)

    def listen(self):
        radio, flag = self.radio, self.stop_flag
        while not flag.is_set():
            try:
                data, (ip, _) = radio.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                if flag.is_set():
                    return
                flag.wait(.5)
                continue
            self.heard(data, ip)

    def heard(self, data, ip):
        try:
            said = json.loads(data)
            if said.get("app") != "lovi-chat" or not local(ip):
                return
            pub, once, port = bytes.fromhex(said["key"]), bytes.fromhex(said["once"]), int(said["port"])
            if len(pub) != 32 or len(once) != 32 or not 0 < port < 65536 or pub == self.pub:
                return
        except (ValueError, KeyError, TypeError, AttributeError):
            return
        with self.lock:
            peer = self.peer(pub)
            if peer is None:
                return
            fresh = not peer.online
            peer.name = str(said.get("name", ""))[:60] or ip
            peer.os = str(said.get("os", ""))[:12]
            peer.version = str(said.get("ver", ""))[:16]
            if isinstance(said.get("can"), list):
                peer.can = tuple(str(x)[:24] for x in said["can"][:64])
            peer.ip, peer.port, peer.once, peer.at = ip, port, once, time.monotonic()
            restore = bool(peer.log) and peer.told != once
            peer.told = once
        if restore:
            self.post(peer, {"type": "sync", "items": self.pack(peer)})
        if fresh:
            self.emit("people", peer.id, None)

    def peer(self, pub):
        pid = crypto.ident(pub)
        found = self.peers.get(pid)
        if found is None:
            if len(self.peers) >= MAX_PEERS:
                spare = next((k for k, p in self.peers.items() if not p.log and not p.online), None)
                if spare is None:
                    return None
                del self.peers[spare]
            found = self.peers[pid] = Peer(pid, pub)
        return found

    def contacts(self):
        with self.lock:
            found = [p for p in self.peers.values() if p.online or p.log]
            return sorted(found, key=lambda p: (not p.online, p.name.lower()))

    # --- конверты ---
    def envelope(self, peer, value):
        key = crypto.session(self.static, self.once, peer.pub, peer.once)
        value = dict(value, n=secrets.token_hex(8))
        return {"key": self.pub.hex(), "once": crypto.public(self.once).hex(),
                "port": self.server.server_address[1] if self.server else 0,
                "box": base64.b64encode(crypto.seal(key, value, self.id, peer.id)).decode()}

    def open(self, data, ip=""):
        """(собеседник, содержимое) или ValueError."""
        try:
            pub, once = bytes.fromhex(data["key"]), bytes.fromhex(data["once"])
            box = base64.b64decode(data["box"])
            if len(pub) != 32 or len(once) != 32 or pub == self.pub:
                raise ValueError("ключ")
            key = crypto.session(self.static, self.once, pub, once)
            value = crypto.unseal(key, box, crypto.ident(pub), self.id)
        except (KeyError, TypeError):
            raise ValueError("конверт")
        with self.lock:
            peer = self.peer(pub)
            if peer is None:
                raise ValueError("слишком много соседей")
            stamp = str(value.get("n"))
            if stamp in peer.seen:
                raise ValueError("повтор")
            peer.seen.add(stamp)
            peer.once, peer.at = once, time.monotonic()
            if ip:
                peer.ip = ip
                peer.port = int(data.get("port") or 0) or peer.port
                peer.name = peer.name or ip
        return peer, value

    def call(self, peer, value, timeout=20):
        """Отправить конверт и получить ответный (или пустой словарь)."""
        connection = http.client.HTTPConnection(peer.ip, peer.port, timeout=timeout)
        try:
            connection.request("POST", "/m", json.dumps(self.envelope(peer, value)).encode(), {"X-LOVI": "1"})
            response = connection.getresponse()
            data = response.read(MAX_BODY)
            if response.status != 200:
                raise OSError("не принято")
            data = json.loads(data or b"{}")
            return self.open(data)[1] if data.get("box") else {}
        except (http.client.HTTPException, ValueError) as problem:
            raise OSError(str(problem))
        finally:
            connection.close()

    def post(self, peer, value, message=None):
        """В очередь собеседника: порядок сообщений сохраняется, окно не ждёт сеть."""
        with self.lock:
            if peer.outbox is None:
                peer.outbox = queue.Queue()
                threading.Thread(target=self.deliver, args=(peer,), daemon=True).start()
        peer.outbox.put((value, message))

    def deliver(self, peer):
        while True:
            value, message = peer.outbox.get()
            try:
                self.call(peer, value)
                ok = True
            except (OSError, ValueError):
                ok = False
            if message is not None:
                with self.lock:
                    if message["state"] != "read":
                        message["state"] = "sent" if ok else "failed"
                self.emit("changed", peer.id, message)

    # --- что отправляем ---
    def add(self, peer, message):
        with self.lock:
            peer.log.append(message)
            del peer.log[:-MAX_LOG]

    def compose(self, kind, **extra):
        return dict({"id": secrets.token_hex(8), "me": True, "kind": kind, "ts": time.time(),
                     "state": "sending", "mine": None, "theirs": None}, **extra)

    def send(self, pid, message):
        with self.lock:
            peer = self.peers.get(pid)
        if peer is None or not peer.online:
            return None
        if message["kind"] not in peer.can:
            self.too_old(peer, message["kind"], LABELS.get(message["kind"], "это"))
            return None
        self.add(peer, message)
        self.post(peer, {"type": "msg", "item": self.wire(peer, message)}, message)
        self.emit("changed", pid, message)
        return message

    # --- у собеседника старая версия ---
    def notice(self, peer, side, label):
        """Служебная карточка в переписке: side «mine» — у него старая, «theirs» — обновиться нам."""
        if (side, label) in peer.nagged:
            return None
        peer.nagged.add((side, label))
        message = {"id": secrets.token_hex(8), "me": side == "mine", "kind": "notice", "side": side,
                   "text": label, "ts": time.time(), "state": "sent", "mine": None, "theirs": None}
        self.add(peer, message)
        return message

    def too_old(self, peer, feature, label):
        """Он этого не умеет: говорим себе и шлём ему приглашение обновиться (его понимает любая версия чата)."""
        with self.lock:
            message = self.notice(peer, "mine", label)
        if message:
            self.post(peer, {"type": "need", "feature": feature, "label": label})
            self.emit("changed", peer.id, message)

    def invite_update(self, peer, label):
        with self.lock:
            message = self.notice(peer, "theirs", str(label).strip()[:80] or "новое")
            if message:
                peer.unread += 1
        if message:
            self.emit("message", peer.id, message)

    def send_text(self, pid, text):
        text = text.strip()[:MAX_TEXT]
        return self.send(pid, self.compose("text", text=text)) if text else None

    def send_file(self, pid, path):
        if not os.path.isfile(path):
            return None
        name = os.path.basename(path)
        kind = "photo" if name.lower().endswith(PICTURES) else "file"
        return self.send(pid, self.compose(kind, name=name, size=os.path.getsize(path), path=str(path),
                                           fid=secrets.token_hex(12), fkey=secrets.token_hex(32)))

    def send_voice(self, pid, wav, seconds):
        if not wav or len(wav) > MAX_VOICE:
            return None
        return self.send(pid, self.compose("voice", data=bytes(wav), secs=int(max(1, seconds))))

    def wire(self, peer, message):
        """Сообщение так, как его увидит сеть: без путей на этом компьютере."""
        item = {k: message[k] for k in ("id", "kind", "ts", "me", "mine", "theirs", "text", "name",
                                         "size", "fid", "fkey", "secs") if k in message}
        if "data" in message:
            item["data"] = base64.b64encode(message["data"]).decode()
        if message.get("fid") and message["me"] and message.get("path"):
            self.offers[message["fid"]] = {"path": message["path"], "key": message["fkey"], "peer": peer.id}
        return item

    def pack(self, peer):
        items, weight = [], 0
        with self.lock:
            for message in reversed(peer.log):
                if message["kind"] == "notice":
                    continue
                weight += len(message.get("data", b"")) * 4 // 3 + len(message.get("text", "")) * 6 + 400
                if weight > MAX_BODY // 2:
                    break
                items.append(self.wire(peer, message))
        return items[::-1]

    def react(self, pid, mid, emoji):
        with self.lock:
            peer = self.peers.get(pid)
            message = peer and peer.find(mid)
            if not message or emoji not in REACTIONS:
                return
            if "react" in peer.can:
                message["mine"] = None if message["mine"] == emoji else emoji
        if "react" not in peer.can:
            return self.too_old(peer, "react", LABELS["react"])
        if peer.online:
            self.post(peer, {"type": "react", "id": mid, "emoji": message["mine"]})
        self.emit("changed", pid, message)

    def typing(self, pid):
        peer = self.peers.get(pid)
        if peer and peer.online and time.monotonic() - getattr(peer, "typed", 0) > 2:
            peer.typed = time.monotonic()
            self.post(peer, {"type": "typing"})

    def mark_read(self, pid):
        with self.lock:
            peer = self.peers.get(pid)
            if not peer or not peer.unread:
                return
            peer.unread = 0
        if peer.online:
            self.post(peer, {"type": "read"})
        self.emit("people", pid, None)

    def retry(self, pid, mid):
        peer = self.peers.get(pid)
        message = peer and peer.find(mid)
        if message and message["me"] and message["state"] == "failed" and peer.online:
            message["state"] = "sending"
            self.post(peer, {"type": "msg", "item": self.wire(peer, message)}, message)
            self.emit("changed", pid, message)

    # --- что приходит ---
    def clean(self, item, me):
        """Сообщение из сети: берём только понятные поля нужных типов."""
        kind = item["kind"]
        if kind not in ("text", "file", "photo", "voice"):
            raise ValueError("вид")
        message = {"id": str(item["id"])[:32], "me": me, "kind": kind, "ts": float(item.get("ts") or time.time()),
                   "state": "sent" if me else "new", "mine": None, "theirs": None}
        if kind == "text":
            message["text"] = str(item["text"])[:MAX_TEXT]
        elif kind == "voice":
            message["data"] = base64.b64decode(item["data"])[:MAX_VOICE]
            message["secs"] = max(1, min(600, int(item.get("secs", 1))))
        else:
            fid, fkey = str(item["fid"]), str(item["fkey"])
            if len(bytes.fromhex(fid)) != 12 or len(bytes.fromhex(fkey)) != 32 or int(item["size"]) < 0:
                raise ValueError("файл")
            message.update(name=bridge.safe_name(item["name"]), size=int(item["size"]), fid=fid, fkey=fkey)
        return message

    def handle(self, peer, value):
        """Разобрать входящее. Возвращает то, что надо ответить, или None."""
        kind = value.get("type")
        if kind == "msg":
            if value["item"].get("kind") not in ("text", "file", "photo", "voice"):   # из более новой версии
                self.invite_update(peer, value.get("label") or "новое сообщение")
                return None
            message = self.clean(value["item"], False)
            with self.lock:
                if peer.find(message["id"]):
                    return None
                self.add(peer, message)
                peer.unread += 1
                peer.typing_at = 0
            if message.get("fid") and peer.id in self.verified:   # от проверенного берём сразу
                self.fetch(peer.id, message["id"])
            self.emit("message", peer.id, message)
        elif kind == "sync":
            self.merge(peer, value.get("items") or [])
        elif kind == "react":
            emoji = value.get("emoji")
            with self.lock:
                message = peer.find(str(value.get("id")))
                if message and (emoji is None or emoji in REACTIONS):
                    message["theirs"] = emoji
            if message:
                self.emit("changed", peer.id, message)
        elif kind == "typing":
            peer.typing_at = time.monotonic()
            self.emit("typing", peer.id, None)
        elif kind == "need":
            self.invite_update(peer, value.get("label"))
        elif kind == "read":
            with self.lock:
                for message in peer.log:
                    if message["me"] and message["state"] == "sent":
                        message["state"] = "read"
            self.emit("changed", peer.id, None)
        elif kind == "sas1":                       # обещание инициатора → наше число
            peer.sas = {"promise": str(value["promise"]), "mine": secrets.token_bytes(16)}
            return {"nonce": peer.sas["mine"].hex()}
        elif kind == "sas2" and peer.sas and "promise" in peer.sas:
            first, second = bytes.fromhex(value["nonce"]), peer.sas["mine"]
            if crypto.promise(first) != peer.sas["promise"]:
                peer.sas = None
                raise ValueError("сверка")
            peer.sas = None
            self.emit("verify", peer.id, crypto.code(self.pub, peer.pub, first, second))
        elif value.get("label"):                   # новая возможность, о которой мы не знаем
            self.invite_update(peer, value["label"])
        return None

    def merge(self, peer, items):
        added = False
        for item in items[:MAX_LOG]:
            try:
                me = not item["me"]
                message = self.clean(item, me)
                for ours, theirs in (("mine", "theirs"), ("theirs", "mine")):
                    if item.get(theirs) in REACTIONS:
                        message[ours] = item[theirs]
            except (ValueError, KeyError, TypeError):
                continue
            if message["state"] == "new":
                message["state"] = "sent"
            if "name" in message:
                kept = os.path.join(self.folder, message["name"])
                if os.path.isfile(kept) and os.path.getsize(kept) == message["size"]:
                    message["path"] = kept
            with self.lock:
                if not peer.find(message["id"]):
                    peer.log.append(message)
                    added = True
        if added:
            with self.lock:
                peer.log.sort(key=lambda m: m["ts"])
                del peer.log[:-MAX_LOG]
            self.emit("changed", peer.id, None)

    # --- сверка значков ---
    def verify(self, pid):
        """Наша сторона сверки (сетевой вызов, звать из потока). Значки или None."""
        peer = self.peers.get(pid)
        if not peer or not peer.online:
            return None
        first = secrets.token_bytes(16)
        try:
            second = bytes.fromhex(self.call(peer, {"type": "sas1", "promise": crypto.promise(first)})["nonce"])
            self.call(peer, {"type": "sas2", "nonce": first.hex()})
        except (OSError, ValueError, KeyError):
            return None
        return crypto.code(self.pub, peer.pub, first, second)

    def trust(self, pid, good):
        self.verified.add(pid) if good else self.verified.discard(pid)
        self.keep(sorted(self.verified))
        self.emit("people", pid, None)

    # --- файлы ---
    def fetch(self, pid, mid):
        peer = self.peers.get(pid)
        message = peer and peer.find(mid)
        if not message or message["me"] or message.get("path") or message.get("progress") is not None:
            return
        message["progress"] = 0.0
        threading.Thread(target=self.download, args=(peer, message), daemon=True).start()

    def download(self, peer, message):
        draft = os.path.join(self.folder, f".{secrets.token_hex(6)}.part")
        connection = http.client.HTTPConnection(peer.ip, peer.port, timeout=60)
        fid, key = message["fid"], bytes.fromhex(message["fkey"])
        try:
            os.makedirs(self.folder, exist_ok=True)
            import shutil
            if shutil.disk_usage(self.folder).free < message["size"] + 50 * 1024 * 1024:
                raise OSError("нет места")
            connection.request("POST", "/file", json.dumps(self.envelope(peer, {"type": "get", "fid": fid})).encode(),
                               {"X-LOVI": "1"})
            response = connection.getresponse()
            if response.status != 200:
                raise OSError("файла больше нет")
            got, number, shown = 0, 0, 0.0
            with open(draft, "wb") as out:
                while True:
                    head = response.read(4)
                    if len(head) != 4:
                        raise OSError("оборвалось")
                    size = int.from_bytes(head, "big")
                    if size > CHUNK + 64:
                        raise ValueError("кусок")
                    box = response.read(size)
                    if size == 16:                       # пустой кусок-печать: конец
                        crypto.unchunk(key, number, box, fid, True)
                        break
                    piece = crypto.unchunk(key, number, box, fid)
                    got += len(piece)
                    if got > message["size"] or self.stop_flag.is_set():
                        raise OSError("не тот размер")
                    out.write(piece)
                    number += 1
                    if time.monotonic() - shown > .15:
                        shown = time.monotonic()
                        message["progress"] = got / max(1, message["size"])
                        self.emit("changed", peer.id, message)
            if got != message["size"]:
                raise OSError("не тот размер")
            target = bridge.free_path(self.folder, message["name"])
            os.replace(draft, target)
            message["path"] = str(target)
        except (OSError, ValueError, http.client.HTTPException):
            message["failed"] = True
        finally:
            connection.close()
            message["progress"] = None
            if os.path.exists(draft):
                os.remove(draft)
            self.emit("changed", peer.id, message)


class _Handler(BaseHTTPRequestHandler):
    server_version = "LOVI"
    sys_version = ""
    timeout = 60

    def log_message(self, *args):
        pass

    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        engine = self.server.engine
        ip = self.client_address[0]
        # свой заголовок не пускает сюда страницы из браузера
        if not local(ip) or self.headers.get("X-LOVI") != "1":
            return self.reply(403, {})
        try:
            length = int(self.headers.get("Content-Length", -1))
            if not 0 < length <= MAX_BODY:
                return self.reply(413, {})
            peer, value = engine.open(json.loads(self.rfile.read(length)), ip)
            if self.path == "/m":
                answer = engine.handle(peer, value)
                return self.reply(200, engine.envelope(peer, answer) if answer else {})
            if self.path == "/file" and value.get("type") == "get":
                return self.give(engine, peer, str(value.get("fid")))
            self.reply(404, {})
        except (ValueError, KeyError, TypeError, AttributeError):
            self.reply(400, {})
        except OSError:
            self.close_connection = True

    def give(self, engine, peer, fid):
        offer = engine.offers.get(fid)
        if not offer or offer["peer"] != peer.id or not os.path.isfile(offer["path"]):
            return self.reply(404, {})
        key = bytes.fromhex(offer["key"])
        self.send_response(200)
        self.end_headers()
        number = 0
        with open(offer["path"], "rb") as source:
            while piece := source.read(CHUNK):
                box = crypto.chunk(key, number, piece, fid)
                self.wfile.write(len(box).to_bytes(4, "big") + box)
                number += 1
        box = crypto.chunk(key, number, b"", fid, True)
        self.wfile.write(len(box).to_bytes(4, "big") + box)
