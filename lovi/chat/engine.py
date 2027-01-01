"""Сеть «Messenger»: поиск соседей, переписка, файлы. Без Qt.

Переписка живёт только в памяти. Пока LOVI открыта хотя бы у одного из двоих, история цела: вернувшемуся
её присылает оставшийся. Вышли оба — её больше нигде нет. Полученные файлы остаются в папке.

Всё, что случилось, уходит в emit(что, id_собеседника, сообщение) из рабочих потоков.
"""
import base64
import hashlib
import http.client
import json
import os
import queue
import secrets
import shutil
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler

from .. import __version__, bridge
from ..nearby import local, system
from . import crypto, fmt, spoil
from .history import History
from .groups import Groups

PORT = 47655
BEAT, FORGET = 2.0, 7.0
MAX_BODY = 14 * 1024 * 1024
MAX_TEXT = 8000
MAX_ARTICLE = 40000
KNOCK_EVERY = 4.0
MAX_VOICE = 5 * 1024 * 1024
MAX_LOG, MAX_PEERS = 2000, 64
CHUNK = 256 * 1024
KINDS = ("text", "file", "photo", "voice", "tool", "article", "sticker", "list", "review", "poll")
REACTIONS = ("❤️", "👍", "😂", "🔥", "😮", "👌")
# что умеет эта версия; новую функцию добавляем сюда и в LABELS, старым соседям придёт карточка «обнови»
FEATURES = ("text", "file", "photo", "voice", "react", "burn", "resume", "tool", "delete", "article", "nudge", "sticker", "reply", "spoiler", "marks", "list", "review", "format", "pin", "quiet", "edit", "group", "history")
LABELS = {"text": "сообщения", "file": "файлы", "photo": "фото", "voice": "голосовые", "react": "реакции",
          "burn": "исчезающие сообщения", "resume": "докачку", "tool": "инструмент LOVI", "delete": "удаление сообщений",
          "article": "статью", "nudge": "тук-тук", "sticker": "стикер", "reply": "ответы на сообщения", "spoiler": "спойлер", "marks": "правки на фото", "list": "чек-листы", "review": "правки по видео и звуку", "format": "оформление текста", "pin": "закреплённые сообщения", "quiet": "сообщения без звука", "edit": "исправление сообщений", "group": "групповые чаты", "history": "загрузку переписки"}
BURNS = {0: "выключены", 10: "через 10 секунд", 60: "через минуту", 3600: "через час", 86400: "через сутки"}
PICTURES = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".tif", ".tiff")


class Peer:
    def __init__(self, pid, pub):
        self.id, self.pub, self.once = pid, pub, b""
        self.name, self.os, self.ip, self.port = "", "", "", 0
        self.at = 0.0
        self.log, self.unread, self.seen = [], 0, set()
        self.typing_at, self.voicing = 0.0, False      # voicing: пишет не текст, а голосовое
        self.told = b""          # разовый ключ, которому уже отдали историю
        self.outbox = None
        self.version, self.can = "", FEATURES
        self.nagged = set()      # о каких нехватках уже сказали
        self.held = []           # (чего ему не хватает, сообщение): уйдут сами, когда обновится
        self.sas = None          # {"promise"|"mine", "theirs"}: идущая сверка
        self.burn = 0            # через сколько секунд после прочтения сообщение пропадает
        self.gone = set()        # удалённое здесь: из чужой истории обратно не берём
        self.wipe = set()        # удалить у него, но ещё не дошло

    @property
    def online(self):
        return bool(self.port) and time.monotonic() - self.at < FORGET

    def find(self, mid):
        return next((m for m in self.log if m["id"] == mid), None)


class Engine(Groups, History):
    def __init__(self, name, folder, keyfile, verified=(), keep=lambda ids: None,
                 emit=lambda what, pid, message: None, port=PORT, known=None, remember=lambda known: None, ips=()):
        self.name, self.folder, self.port = name[:60] or "Компьютер", folder, port
        self.static = crypto.load(keyfile)
        self.once = crypto.X25519PrivateKey.generate()
        self.pub = crypto.public(self.static)
        self.id = crypto.ident(self.pub)
        self.verified, self.keep, self.emit = set(verified), keep, emit
        self.known, self.save_known = dict(known or {}), remember   # id → имя: кто был знаком раньше
        self.manual = dict.fromkeys(ips)   # адрес → None (введён человеком) или когда он сам стучался к нам
        self.ips = []                      # наши адреса в сети, обновляет beacon
        self.receipts = self.shows_typing = self.autofile = True     # из настроек приватности
        self.lock = threading.RLock()
        self.replying = {}      # собеседник → на какое сообщение отвечаем следующим
        self.extra = {}          # pid -> {"quiet": да, "burn": секунды} для следующей отправки
        self.veiled = set()      # кому сейчас шлём под спойлером
        self.forwarding = False
        self.peers = {}
        self.groups, self.left = {}, set()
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
        with self.lock:
            for peer in self.peers.values():
                for message in peer.log:
                    self.drop_part(message)

    # --- поиск ---
    def hello(self, direct=False):
        extra = {"direct": True} if direct else {}      # «пришёл по адресу, ответь тем же»
        return json.dumps({**extra, "app": "lovi-chat", "v": 1, "name": self.name, "os": system(),
                           "port": self.server.server_address[1], "key": self.pub.hex(),
                           "once": crypto.public(self.once).hex(), "ver": __version__, "can": list(FEATURES)}).encode()

    def beacon(self):
        radio, flag = self.radio, self.stop_flag
        while not flag.is_set():
            targets = {"255.255.255.255"}
            self.ips = bridge.addresses()
            targets |= {ip.rsplit(".", 1)[0] + ".255" for ip in self.ips}
            for target in targets:
                try:
                    radio.sendto(self.hello(), (target, self.port))
                except (OSError, AttributeError):
                    pass
            for ip, asked in list(self.manual.items()):     # широковещание не доходит: стучим напрямую
                if asked is not None and time.monotonic() - asked > 60:
                    self.manual.pop(ip, None)
                else:
                    self.knock_at(ip)
            self.sweep()
            flag.wait(BEAT)

    def knock_at(self, ip):
        try:
            self.radio.sendto(self.hello(True), (ip, self.port))
        except (OSError, AttributeError):
            pass

    def reach(self, ip):
        """Подключиться по адресу. Возвращает причину отказа или пустую строку."""
        ip = ip.strip()
        parts = ip.split(".")
        if len(parts) != 4 or not all(x.isdigit() and int(x) < 256 for x in parts) or not local(ip):
            return "Нужен адрес из вашей сети, например 192.168.1.15"
        if ip in self.ips:
            return "Это адрес этого компьютера"
        self.manual[ip] = None
        self.knock_at(ip)
        return ""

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
        if said.get("direct") and self.manual.get(ip, 0) is not None and (ip in self.manual or len(self.manual) < 64):
            first = ip not in self.manual
            self.manual[ip] = time.monotonic()
            if first:
                self.knock_at(ip)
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
            self.warn(peer)
            self.emit("people", peer.id, None)
            for mid in list(peer.wipe):                     # связь пропадала: досылаем удаление
                self.post(peer, {"type": "delete", "id": mid})
            self.flush(peer)
            self.release(peer)
            for message in [m for m in peer.log if m.get("stalled")]:   # вернулся: докачиваем сами
                self.fetch(peer.id, message["id"])

    # --- знакомые и их ключи ---
    def suspect(self, peer):
        """Имя знакомое, а ключ нет: переустановка или кто-то выдаёт себя за него."""
        if peer.id in self.groups or peer.id in self.known or peer.id in self.verified or not peer.name:
            return False
        name = peer.name.casefold()
        return any(str(n).casefold() == name for n in self.known.values())

    def remember(self, peer, sure=False):
        if peer.name and (sure or not self.suspect(peer)) and self.known.get(peer.id) != peer.name:
            self.known[peer.id] = peer.name
            while len(self.known) > 200:
                del self.known[next(iter(self.known))]
            self.save_known(dict(self.known))

    def warn(self, peer):
        with self.lock:
            if not self.suspect(peer) or any(m.get("side") == "key" for m in peer.log):
                return
            before = next(k for k, n in reversed(self.known.items()) if str(n).casefold() == peer.name.casefold())
            message = {"id": secrets.token_hex(8), "me": False, "kind": "notice", "side": "key", "text": peer.name,
                       "was": str(before)[:4].upper(), "now": peer.id[:4].upper(),
                       "ts": time.time(), "state": "sent", "mine": None, "theirs": None}
            self.add(peer, message)
            peer.unread += 1
        self.emit("message", peer.id, message)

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

    def wipe_all(self):
        """Стереть всю переписку на этом компьютере. Собеседникам ничего не удаляется."""
        with self.lock:
            peers = [*self.peers.values(), *self.groups.values()]
        for peer in peers:
            for message in list(peer.log):
                self.forget(peer, message["id"])
            peer.unread = 0
        self.emit("people", "", None)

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
            if ok and value.get("type") == "delete":
                peer.wipe.discard(value["id"])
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
        if message["kind"] != "notice":
            self.remember(peer)

    def compose(self, kind, **extra):
        return dict({"id": secrets.token_hex(8), "me": True, "kind": kind, "ts": time.time(),
                     "state": "sending", "mine": None, "theirs": None}, **extra)

    def send(self, pid, message):
        with self.lock:
            group, peer = self.groups.get(pid), self.peers.get(pid)
        if group is not None:
            return self.send_group(group, message)
        if peer is None or not peer.online:
            return None
        if message["kind"] not in peer.can:
            return self.hold(peer, message, message["kind"])
        if message.get("marks") and "marks" not in peer.can:     # без плашек это просто то же фото
            return self.hold(peer, message, "marks")
        if message["kind"] == "text" and "format" not in peer.can:
            message["text"] = fmt.bare(message["text"])          # старой версии — без оформления, но с ||спойлером||
        veiled = message.pop("veil", False) or pid in self.veiled
        if (veiled or spoil.secret(message.get("text", ""))) and "spoiler" not in peer.can:
            return self.hold(peer, message, "spoiler")           # старая версия показала бы скрытое: пока не шлём
        if veiled:
            if message["kind"] == "text":
                plain, spans = fmt.parse(message["text"])
                message["text"] = fmt.build(plain, dict(spans, spoil=[(0, len(plain))]))
                if "format" not in peer.can:
                    message["text"] = fmt.bare(message["text"])
            else:
                message["spoiler"] = True
        extra = self.extra.get(pid) or {}            # «без звука» и свой таймер для этой отправки
        for need, on in (("quiet", extra.get("quiet")), ("burn", extra.get("burn"))):
            if on and need not in peer.can:
                self.too_old(peer, need, LABELS[need])
                return None
        quoted = self.replying.pop(pid, None)
        if quoted and peer.find(quoted):
            message["reply"] = quoted                # только номер: удалённое или сгоревшее не воскреснет цитатой
        if extra.get("quiet"):
            message["quiet"] = True
        if extra.get("burn") or peer.burn:
            message["burn"] = extra.get("burn") or peer.burn
        if extra:
            extra["used"] = True      # окно снимет выбор, когда уйдёт вся пачка файлов
        if self.forwarding:
            message["fwd"] = True
        self.add(peer, message)
        if "reply" in message and "reply" not in peer.can:
            self.too_old(peer, "reply", LABELS["reply"])
        self.post(peer, {"type": "msg", "item": self.wire(peer, message)}, message)
        self.emit("changed", pid, message)
        return message

    # --- ждут, пока он обновится ---
    def hold(self, peer, message, need):
        """Ему такое не открыть: говорим об этом и держим сообщение у себя до обновления."""
        if pid_veiled := peer.id in self.veiled:
            message["veil"] = pid_veiled
        quoted = self.replying.pop(peer.id, None)
        if quoted:
            message["reply"] = quoted
        extra = self.extra.get(peer.id) or {}
        message.update({key: extra[key] for key in ("quiet", "burn") if extra.get(key)})
        if extra:
            extra["used"] = True
        with self.lock:
            peer.held = [*peer.held, (need, message)][-20:]
        self.too_old(peer, need, LABELS.get(need, "это"), held=True)
        return None

    def release(self, peer):
        """Обновился: досылаем то, что ждало."""
        with self.lock:
            ready = [m for need, m in peer.held if need in peer.can]
            peer.held = [(need, m) for need, m in peer.held if need not in peer.can]
        for message in ready:
            if message.get("path") and not os.path.isfile(message["path"]):
                continue
            message["ts"] = time.time()
            self.send(peer.id, message)

    # --- исчезающие ---
    def set_burn(self, pid, seconds):
        peer = self.peers.get(pid)
        if not peer or not peer.online or seconds not in BURNS or seconds == peer.burn:
            return
        if "burn" not in peer.can:
            return self.too_old(peer, "burn", LABELS["burn"])
        self.burn_changed(peer, seconds, True)
        self.post(peer, {"type": "burn", "secs": seconds})

    def burn_changed(self, peer, seconds, me):
        with self.lock:
            peer.burn = seconds
            message = {"id": secrets.token_hex(8), "me": me, "kind": "notice", "side": "burn",
                       "text": BURNS[seconds], "ts": time.time(), "state": "sent", "mine": None, "theirs": None}
            self.add(peer, message)
        self.emit("changed", peer.id, message)

    def burn_from(self, message):
        """Прочитано — пошёл отсчёт."""
        if message.get("burn") and not message.get("dies"):
            message["dies"] = time.time() + message["burn"]

    def sweep(self, now=None):
        now = now or time.time()
        gone = []
        with self.lock:
            for peer in self.peers.values():
                dead = [m for m in peer.log if m.get("dies") and m["dies"] <= now]
                for message in dead:
                    peer.log.remove(message)
                    self.offers.pop(message.get("fid"), None)
                    self.drop_part(message)
                if dead:
                    peer.unread = min(peer.unread, sum(not m["me"] for m in peer.log))
                    gone.append(peer.id)
        for pid in gone:
            self.emit("changed", pid, None)

    # --- удаление ---
    def forget(self, peer, mid):
        """Убрать сообщение из памяти этого компьютера."""
        with self.lock:
            message = peer.find(mid)
            if not message:
                return None
            peer.log.remove(message)
            peer.gone.add(mid)
            if message.get("fid"):
                self.offers.pop(message["fid"], None)
            self.drop_part(message)
            peer.unread = min(peer.unread, sum(not m["me"] for m in peer.log))
        return message

    def delete(self, pid, mid, both=False):
        """both — и у него тоже (только своё и только когда он в сети). Уже принятые файлы остаются в папке."""
        peer = self.chat(pid)
        message = peer and peer.find(mid)
        if not message:
            return False
        if both:
            if not message["me"] or not peer.online:
                return False
            if "delete" not in peer.can:
                self.too_old(peer, "delete", LABELS["delete"])
                return False
        notice = message["kind"] == "notice"
        self.forget(peer, mid)
        if both:
            peer.wipe.add(mid)
            self.post(peer, {"type": "delete", "id": mid})
        elif peer.online and not notice and pid not in self.groups:      # пусть не присылает это обратно вместе с историей
            self.post(peer, {"type": "hide", "id": mid})
        self.emit("changed", pid, None)
        return True

    def pin(self, pid, mid, on=True, both=False):
        """Закрепить или открепить; both — и у него тоже (когда он в сети)."""
        peer = self.chat(pid)
        message = peer and peer.find(mid)
        if not message or message["kind"] == "notice":
            return False
        if both:
            if pid in self.groups or not peer.online:
                return False
            if "pin" not in peer.can:
                self.too_old(peer, "pin", LABELS["pin"])
                return False
        with self.lock:
            if not on:
                message.pop("pin", None)
            elif both or message.get("pin") != "both":
                message["pin"] = "both" if both else "me"
        if both:
            self.post(peer, {"type": "pin", "id": mid, "on": bool(on)})
        self.emit("changed", pid, message)
        return True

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

    def too_old(self, peer, feature, label, held=False):
        """Он этого не умеет: говорим себе и шлём ему приглашение обновиться (его понимает любая версия чата)."""
        with self.lock:
            message = self.notice(peer, "mine", label)
        if message:
            message["held"] = held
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

    def queue_text(self, pid, text):
        """Он не в сети: держим у себя и отправим, как только появится (пока открыта LOVI)."""
        peer = self.peers.get(pid)
        text = text.strip()[:MAX_TEXT]
        if not peer or not text:
            return None
        if peer.online:
            return self.send_text(pid, text)
        message = self.compose("text", text=text)
        message["state"] = "queued"
        self.add(peer, message)
        self.emit("changed", pid, message)
        return message

    def flush(self, peer):
        for message in [m for m in peer.log if m["state"] == "queued"]:
            if "format" not in peer.can:
                if spoil.secret(message["text"]) and "spoiler" not in peer.can:
                    message["state"] = "failed"
                    self.too_old(peer, "spoiler", LABELS["spoiler"])
                    continue
                message["text"] = fmt.bare(message["text"])
            message["state"] = "sending"
            self.post(peer, {"type": "msg", "item": self.wire(peer, message)}, message)
            self.emit("changed", peer.id, message)

    def edit(self, pid, mid, text):
        """Исправить своё текстовое сообщение — у обоих."""
        peer = self.peers.get(pid)
        message = peer and peer.find(mid)
        text = text.strip()[:MAX_TEXT]
        if not message or not text or not message["me"] or message["kind"] != "text":
            return False
        if text == message["text"]:
            return True
        waiting = message["state"] == "queued"
        if not waiting:
            if not peer.online:
                return False
            if "edit" not in peer.can:
                self.too_old(peer, "edit", LABELS["edit"])
                return False
        with self.lock:
            message["text"] = text
            if not waiting:
                message["edited"] = True
        if not waiting:
            self.post(peer, {"type": "edit", "id": mid, "text": text})
        self.emit("changed", pid, message)
        return True

    def forward(self, pid, message):
        """Переслать то, что есть у нас, другому соседу. Цитата и тихий режим сюда не переезжают."""
        kind = message["kind"]
        path = message.get("path")
        if kind in ("file", "photo") and not (path and os.path.isfile(path)):
            return None
        saved = self.replying.pop(pid, None), self.extra.pop(pid, None), set(self.veiled)
        self.forwarding = True
        self.veiled = {pid} if message.get("spoiler") else set()
        try:
            if kind == "text":
                return self.send_text(pid, message["text"])
            if kind == "article":
                return self.send_article(pid, message["text"])
            if kind == "sticker":
                return self.send_sticker(pid, message["sticker"])
            if kind == "tool":
                return self.send_tool(pid, message["tool"], message["title"])
            if kind == "voice":
                return self.send_voice(pid, message["data"], message["secs"])
            if kind == "list":
                return self.send_list(pid, message["title"], [row["t"] for row in message["items"]])
            if kind == "photo" and message.get("marks"):
                return self.send_marks(pid, path, message["marks"])
            if kind in ("file", "photo"):
                return self.send_file(pid, path)
            return None
        finally:
            self.forwarding = False
            self.veiled = saved[2]
            if saved[0]:
                self.replying[pid] = saved[0]
            if saved[1]:
                self.extra[pid] = saved[1]

    def send_file(self, pid, path):
        if not os.path.isfile(path):
            return None
        name = os.path.basename(path)
        kind = "photo" if name.lower().endswith(PICTURES) else "file"
        return self.send(pid, self.compose(kind, name=name, size=os.path.getsize(path), path=str(path),
                                           fid=secrets.token_hex(12), fkey=secrets.token_hex(32)))

    def send_marks(self, pid, path, points):
        """Фото вместе с точками-замечаниями."""
        points = self.tidy_marks(points)
        if not points or not os.path.isfile(path):
            return None
        name = os.path.basename(path)
        return self.send(pid, self.compose("photo", name=name, size=os.path.getsize(path), path=str(path),
                                           fid=secrets.token_hex(12), fkey=secrets.token_hex(32), marks=points))

    @staticmethod
    def tidy_marks(points):
        found = []
        for point in list(points)[:30]:
            try:
                x, y, words = float(point["x"]), float(point["y"]), str(point["t"]).strip()[:300]
            except (KeyError, TypeError, ValueError):
                continue
            if words and 0 <= x <= 1 and 0 <= y <= 1:
                found.append({"x": x, "y": y, "t": words, "mine": bool(point.get("mine"))})
        return found

    def send_list(self, pid, title, rows):
        rows = self.tidy_rows([{"t": row} for row in rows])
        return self.send(pid, self.compose("list", title=title.strip()[:80] or "Чек-лист", items=rows)) if rows else None

    @staticmethod
    def tidy_rows(rows):
        found = []
        for row in list(rows)[:30]:
            words = str(row.get("t", "")).strip()[:200] if isinstance(row, dict) else ""
            if words:
                found.append({"t": words, "done": bool(row.get("done"))})
        return found

    def send_review(self, pid, ref, name, notes):
        """Замечания к видео, которое у него уже есть: само видео повторно не гоняем."""
        notes = self.tidy_notes(notes)
        return self.send(pid, self.compose("review", ref=ref, name=name[:200], items=notes)) if notes else None

    @staticmethod
    def tidy_notes(notes):
        found = []
        for note in list(notes)[:30]:
            try:
                start, words = float(note["s"]), str(note["t"]).strip()[:200]
                if not words or not 0 <= start <= 360000:
                    continue
                clean = {"s": start, "t": words, "mine": bool(note.get("mine")), "done": bool(note.get("done"))}
                if note.get("e") is not None and start < float(note["e"]) <= 360000:
                    clean["e"] = float(note["e"])
                if note.get("x") is not None and 0 <= float(note["x"]) <= 1 and 0 <= float(note["y"]) <= 1:
                    clean.update(x=float(note["x"]), y=float(note["y"]))
            except (KeyError, TypeError, ValueError):
                continue
            found.append(clean)
        return found

    def tick(self, pid, mid, n):
        """Отметить пункт: видно обоим."""
        with self.lock:
            peer = self.peers.get(pid)
            message = peer and peer.find(mid)
            if not message or message["kind"] not in ("list", "review") or not 0 <= n < len(message["items"]) or not peer.online:
                return False
            row = message["items"][n]
            row["done"] = not row["done"]
            done = row["done"]
        self.post(peer, {"type": "tick", "id": mid, "row": n, "done": done})
        self.emit("changed", pid, message)
        return True

    def send_article(self, pid, words):
        words = words.strip()[:MAX_ARTICLE]
        return self.send(pid, self.compose("article", text=words)) if words else None

    def nudge(self, pid):
        """Постучаться. False — не в сети, не умеет или только что стучали."""
        peer = self.peers.get(pid)
        if not peer or not peer.online:
            return False
        if "nudge" not in peer.can:
            self.too_old(peer, "nudge", LABELS["nudge"])
            return False
        if time.monotonic() - getattr(peer, "knocked", -KNOCK_EVERY) < KNOCK_EVERY:
            return False
        peer.knocked = time.monotonic()
        self.post(peer, {"type": "nudge"})
        return True

    def send_tool(self, pid, key, title):
        return self.send(pid, self.compose("tool", tool=str(key)[:32], title=str(title)[:60]))

    def send_sticker(self, pid, sid):
        return self.send(pid, self.compose("sticker", sticker=str(sid)[:24]))

    def send_voice(self, pid, wav, seconds):
        if not wav or len(wav) > MAX_VOICE:
            return None
        return self.send(pid, self.compose("voice", data=bytes(wav), secs=int(max(1, seconds))))

    def wire(self, peer, message):
        """Сообщение так, как его увидит сеть: без путей на этом компьютере."""
        item = {k: message[k] for k in ("id", "kind", "ts", "me", "mine", "theirs", "text", "sticker", "reply", "spoiler", "marks", "title", "items", "ref", "name",
                                         "size", "fid", "fkey", "secs", "burn", "quiet", "fwd", "edited", "tool", "title") if k in message}
        if message.get("pin") == "both":
            item["pin"] = "both"
        if message.get("dies"):
            item["left"] = max(0.0, message["dies"] - time.time())
        if "data" in message:
            item["data"] = base64.b64encode(message["data"]).decode()
        if message.get("fid") and message["me"] and message.get("path"):
            offer = self.offers.get(message["fid"])
            if offer and message.get("group"):
                offer["peers"].add(peer.id)
            stat = os.stat(message["path"]) if os.path.isfile(message["path"]) else None
            self.offers.setdefault(message["fid"], {"path": message["path"], "key": message["fkey"], "peer": peer.id,
                                                    "peers": {peer.id},
                                                    "stamp": stat and (stat.st_size, stat.st_mtime_ns)})
        return item

    def pack(self, peer):
        items, weight = [], 0
        with self.lock:
            for message in reversed(peer.log):
                if message["kind"] == "notice" or message.get("hidden_there") or message["state"] == "queued":
                    continue
                weight += len(message.get("data", b"")) * 4 // 3 + len(message.get("text", "")) * 6 + 400
                weight += sum(len(m["t"]) * 6 + 80 for m in (*message.get("marks", ()), *message.get("items", ())))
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

    def typing(self, pid, voice=False):
        peer = self.peers.get(pid)
        if self.shows_typing and peer and peer.online and time.monotonic() - getattr(peer, "typed", 0) > 2:
            peer.typed = time.monotonic()
            self.post(peer, {"type": "typing", "voice": True} if voice else {"type": "typing"})

    def mark_read(self, pid):
        with self.lock:
            peer = self.chat(pid)
            if not peer or not peer.unread:
                return
            peer.unread = 0
            # без отчётов о прочтении всё равно сообщаем про исчезающие: иначе у него они не пропадут
            tell = self.receipts or any(m.get("burn") and not m["me"] for m in peer.log)
            for message in peer.log:
                if not message["me"]:
                    self.burn_from(message)
        if pid not in self.groups and peer.online and tell:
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
        if kind not in KINDS:
            raise ValueError("вид")
        message = {"id": str(item["id"])[:32], "me": me, "kind": kind, "ts": float(item.get("ts") or time.time()),
                   "state": "sent" if me else "new", "mine": None, "theirs": None}
        if item.get("burn") in BURNS and item["burn"]:
            message["burn"] = item["burn"]
            if "left" in item:
                message["dies"] = time.time() + min(float(item["left"]), item["burn"])
        if item.get("spoiler"):
            message["spoiler"] = True
        if item.get("quiet"):
            message["quiet"] = True
        for flag in ("fwd", "edited"):
            if item.get(flag):
                message[flag] = True
        if item.get("reply"):
            message["reply"] = str(item["reply"])[:32]
        if kind == "text":
            message["text"] = str(item["text"])[:MAX_TEXT]
        elif kind == "article":
            message["text"] = str(item["text"])[:MAX_ARTICLE]
        elif kind == "tool":
            message["tool"], message["title"] = str(item["tool"])[:32], str(item.get("title", ""))[:60]
        elif kind == "sticker":
            message["sticker"] = str(item["sticker"])[:24]
        elif kind == "list":
            message.update(title=str(item["title"])[:80], items=self.tidy_rows(item["items"]))
            if not message["items"]:
                raise ValueError("пустой список")
        elif kind == "poll":
            message.update(title=str(item["title"])[:200], votes={},
                           items=[{"t": str(row["t"])[:100]} for row in list(item["items"])[:8]])
            if len(message["items"]) < 2:
                raise ValueError("пустой опрос")
        elif kind == "review":
            message.update(ref=str(item["ref"])[:32], name=bridge.safe_name(item["name"]),
                           items=self.tidy_notes(item["items"]))
            if not message["items"]:
                raise ValueError("пустой разбор")
        elif kind == "voice":
            message["data"] = base64.b64decode(item["data"])[:MAX_VOICE]
            message["secs"] = max(1, min(600, int(item.get("secs", 1))))
        else:
            fid, fkey = str(item["fid"]), str(item["fkey"])
            if len(bytes.fromhex(fid)) != 12 or len(bytes.fromhex(fkey)) != 32 or int(item["size"]) < 0:
                raise ValueError("файл")
            message.update(name=bridge.safe_name(item["name"]), size=int(item["size"]), fid=fid, fkey=fkey)
            points = self.tidy_marks(item.get("marks") or []) if kind == "photo" else []
            if points:
                message["marks"] = points
        return message

    def handle(self, peer, value):
        """Разобрать входящее. Возвращает то, что надо ответить, или None."""
        kind = value.get("type")
        if kind == "vote":
            return self.voted(peer, value)
        if str(kind).startswith("hist"):
            return self.history_message(peer, value)
        if kind == "msg":
            if value["item"].get("kind") not in KINDS:   # из более новой версии
                self.invite_update(peer, value.get("label") or "новое сообщение")
                return None
            if value["item"].get("group"):
                return self.receive_group(peer, value["item"])
            if value["item"].get("kind") == "poll":      # опросы только в группах
                return None
            message = self.clean(value["item"], False)
            self.warn(peer)
            with self.lock:
                if peer.find(message["id"]):
                    return None
                self.add(peer, message)
                peer.unread += 1
                peer.typing_at = 0
            if message.get("fid") and self.autofile and peer.id in self.verified:   # от проверенного берём сразу
                self.fetch(peer.id, message["id"])
            self.emit("message", peer.id, message)
        elif kind == "edit":
            with self.lock:
                message = peer.find(str(value.get("id")))
                words = str(value.get("text", ""))[:MAX_TEXT]
                ok = bool(message and not message["me"] and message["kind"] == "text" and words)
                if ok:
                    message.update(text=words, edited=True)
            if ok:
                self.emit("changed", peer.id, message)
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
        elif kind == "tick":
            with self.lock:
                message = peer.find(str(value.get("id")))
                n = value.get("row")
                ok = bool(message and message["kind"] in ("list", "review") and type(n) is int and 0 <= n < len(message["items"]))
                if ok:
                    message["items"][n]["done"] = bool(value.get("done"))
            if ok:
                self.emit("changed", peer.id, message)
        elif kind == "pin":
            with self.lock:
                message = peer.find(str(value.get("id")))
                if message and message["kind"] != "notice":
                    if value.get("on"):
                        message["pin"] = "both"
                    elif message.get("pin") == "both":      # своё личное закрепление не трогаем
                        message.pop("pin")
            if message:
                self.emit("changed", peer.id, message)
        elif kind == "typing":
            peer.typing_at, peer.voicing = time.monotonic(), value.get("voice") is True
            self.emit("typing", peer.id, None)
        elif kind == "nudge":
            if time.monotonic() - getattr(peer, "heard_knock", -KNOCK_EVERY) >= KNOCK_EVERY - 1:   # не дятел
                peer.heard_knock = time.monotonic()
                self.emit("nudge", peer.id, None)
        elif kind == "delete":
            message = peer.find(str(value.get("id")))
            if message and not message["me"] and self.forget(peer, message["id"]):   # удалить можно только своё
                self.emit("removed", peer.id, message)
        elif kind == "hide":
            with self.lock:
                message = peer.find(str(value.get("id")))
                if message:
                    message["hidden_there"] = True
        elif kind == "burn":
            if value.get("secs") in BURNS and value["secs"] != peer.burn:
                self.burn_changed(peer, value["secs"], False)
        elif kind == "need":
            self.invite_update(peer, value.get("label"))
        elif kind == "read":
            with self.lock:
                for message in peer.log:
                    if message["me"] and message["state"] == "sent":
                        message["state"] = "read"
                        self.burn_from(message)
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
            if item.get("pin") == "both":
                message["pin"] = "both"
            if message["state"] == "new":
                message["state"] = "sent"
            if "name" in message:
                kept = os.path.join(self.folder, message["name"])
                if os.path.isfile(kept) and os.path.getsize(kept) == message["size"]:
                    message["path"] = kept
            with self.lock:
                if not peer.find(message["id"]) and message["id"] not in peer.gone:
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
        peer = self.peers.get(pid)
        if good and peer:
            with self.lock:                       # сверили: предупреждение больше не нужно
                peer.log[:] = [m for m in peer.log if m.get("side") != "key"]
                peer.unread = min(peer.unread, sum(not m["me"] for m in peer.log))
            self.remember(peer, True)
        self.keep(sorted(self.verified))
        self.emit("people", pid, None)

    # --- файлы ---
    def fetch(self, pid, mid):
        chat = self.chat(pid)
        message = chat and chat.find(mid)
        peer = self.peers.get(message.get("from", pid)) if message else None
        if peer is None or not message or (message["me"] and not message.get("restore")) or message.get("path") or message.get("progress") is not None:
            return
        message["progress"] = self.got(message) / max(1, message["size"])
        message.pop("failed", None)
        message.pop("stalled", None)
        threading.Thread(target=self.download, args=(peer, message), daemon=True).start()

    def got(self, message):
        """Сколько уже лежит в черновике: только целые куски."""
        try:
            size = os.path.getsize(message["part"])
        except (KeyError, OSError):
            return 0
        return min(size, message["size"]) // CHUNK * CHUNK

    def drop_part(self, message):
        draft = message.pop("part", None)
        if draft and os.path.exists(draft):
            try:
                os.remove(draft)
            except OSError:
                pass

    def download(self, peer, message):
        """Принять файл. Оборвалась связь — черновик остаётся, в следующий раз продолжаем с того же места."""
        connection = http.client.HTTPConnection(peer.ip, peer.port, timeout=60)
        fid = message["fid"]
        try:
            os.makedirs(self.folder, exist_ok=True)
            got = self.got(message)
            if not got:
                self.drop_part(message)
                message["part"] = os.path.join(self.folder, f".{secrets.token_hex(6)}.part")
            if shutil.disk_usage(self.folder).free < message["size"] - got + 50 * 1024 * 1024:
                raise OSError("нет места")
            salt = secrets.token_bytes(16)       # на каждую попытку свой ключ: номера кусков не повторяются
            key = hashlib.sha256(bytes.fromhex(message["fkey"]) + salt).digest()
            ask = {"type": "get", "fid": fid, "from": got // CHUNK, "salt": salt.hex()}
            connection.request("POST", "/file", json.dumps(self.envelope(peer, ask)).encode(), {"X-LOVI": "1"})
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError("файла больше нет")
            number, shown, mark, before = got // CHUNK, 0.0, time.monotonic(), got
            with open(message["part"], "r+b" if got else "wb") as out:
                out.seek(got)
                out.truncate()
                while True:
                    head = response.read(4)
                    if len(head) != 4:
                        raise OSError("оборвалось")
                    size = int.from_bytes(head, "big")
                    if size > CHUNK + 64:
                        raise ValueError("кусок")
                    box = response.read(size)
                    if len(box) != size:
                        raise OSError("оборвалось")
                    if size == 16:                       # пустой кусок-печать: конец
                        crypto.unchunk(key, number, box, fid, True)
                        break
                    piece = crypto.unchunk(key, number, box, fid)
                    got += len(piece)
                    if got > message["size"]:
                        raise ValueError("не тот размер")
                    if self.stop_flag.is_set():
                        raise OSError("выходим")
                    out.write(piece)
                    number += 1
                    now = time.monotonic()
                    if now - shown > .15:
                        shown = now
                        message["progress"] = got / max(1, message["size"])
                        message["speed"] = (got - before) / max(.001, now - mark)
                        self.emit("changed", message.get("group") or peer.id, message)
            if got != message["size"]:
                raise ValueError("не тот размер")
            target = bridge.free_path(self.folder, message["name"])
            os.replace(message.pop("part"), target)
            message["path"] = str(target)
        except (OSError, http.client.HTTPException):
            message["failed"] = True
            message["stalled"] = self.got(message) > 0
        except ValueError:
            message["failed"] = True
            self.drop_part(message)
        finally:
            connection.close()
            message["progress"] = message["speed"] = None
            if self.stop_flag.is_set():
                self.drop_part(message)
            self.emit("changed", message.get("group") or peer.id, message)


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
                return self.give(engine, peer, value)
            self.reply(404, {})
        except (ValueError, KeyError, TypeError, AttributeError):
            self.reply(400, {})
        except OSError:
            self.close_connection = True

    def give(self, engine, peer, ask):
        fid = str(ask.get("fid"))
        offer = engine.offers.get(fid)
        if not offer or peer.id not in offer.get("peers", (offer["peer"],)) or not os.path.isfile(offer["path"]):
            return self.reply(404, {})
        stat = os.stat(offer["path"])
        if offer["stamp"] and offer["stamp"] != (stat.st_size, stat.st_mtime_ns):   # файл поменяли: куски не склеятся
            return self.reply(404, {})
        number, salt = int(ask["from"]), bytes.fromhex(ask["salt"])
        if not 0 <= number <= stat.st_size // CHUNK or len(salt) != 16:
            return self.reply(400, {})
        key = hashlib.sha256(bytes.fromhex(offer["key"]) + salt).digest()
        self.send_response(200)
        self.end_headers()
        with open(offer["path"], "rb") as source:
            source.seek(number * CHUNK)
            while piece := source.read(CHUNK):
                box = crypto.chunk(key, number, piece, fid)
                self.wfile.write(len(box).to_bytes(4, "big") + box)
                number += 1
        box = crypto.chunk(key, number, b"", fid, True)
        self.wfile.write(len(box).to_bytes(4, "big") + box)
