"""Загрузка переписки с его компьютера: выбираешь что и за какое время, он разрешает, сообщения приходят
порциями, файлы докачиваются как обычные. Доверенным (сверенные значки) отдаётся без вопроса.
Удалённое и исчезающее не передаётся."""
import os
import threading
import time

SCOPES = {"light": ("text", "article", "tool", "sticker", "list", "review"),
          "media": ("text", "article", "tool", "sticker", "list", "review", "voice", "photo"),
          "all": ("text", "article", "tool", "sticker", "list", "review", "voice", "photo", "file")}
BATCH = 4 * 1024 * 1024


class History:
    """Часть Engine."""

    def history_items(self, peer, since, scope):
        with self.lock:
            return [m for m in peer.log
                    if m["kind"] in SCOPES[scope] and m["ts"] >= since and m["state"] != "queued"
                    and not m.get("burn") and not m.get("hidden_there")]

    @staticmethod
    def history_weight(message):
        """Сколько байт займёт у получателя: текст, голос и сам файл."""
        size = len(message.get("data", b"")) + len(message.get("text", "").encode("utf-8"))
        if message.get("fid"):
            path = message.get("path")
            size += message.get("size", 0) if path and os.path.isfile(path) else 0
        return size

    def history_sizes(self, peer, since):
        out = {}
        for scope in SCOPES:
            items = self.history_items(peer, since, scope)
            out[scope] = [len(items), sum(map(self.history_weight, items))]
        return out

    # --- тот, кто просит ---
    def ask_sizes(self, pid, since):
        """Сетевой вызов, звать из потока. {объём: [сообщений, байт]} или None."""
        peer = self.peers.get(pid)
        if not peer or not peer.online:
            return None
        try:
            answer = self.call(peer, {"type": "histsize", "since": since})
            return {scope: [int(answer[scope][0]), int(answer[scope][1])] for scope in SCOPES}
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return None

    def ask_history(self, pid, since, scope):
        peer = self.peers.get(pid)
        if not peer or not peer.online:
            return False
        peer.asked = scope
        self.post(peer, {"type": "history", "since": since, "scope": scope})
        return True

    def take_history(self, peer, items, last):
        scope = getattr(peer, "asked", None)
        if scope is None:                       # не просили — не берём
            return
        ids = {str(item.get("id"))[:32] for item in items if isinstance(item, dict)}
        with self.lock:
            had = {m["id"] for m in peer.log}
        self.merge(peer, items)                  # удалённое у себя остаётся удалённым
        with self.lock:
            came = [m for m in peer.log if m["id"] in ids]
        fresh = 0
        for message in came:                     # сообщение могло уже быть, а файла при нём нет
            missing = message.get("fid") and not message.get("path") and message.get("progress") is None
            if missing and message["kind"] in SCOPES[scope]:
                message["restore"] = True        # и своё можно скачать обратно
                self.fetch(peer.id, message["id"])
            fresh += bool(message["id"] not in had or (missing and message["kind"] in SCOPES[scope]))
        peer.taken = getattr(peer, "taken", 0) + fresh
        if last:
            count, peer.taken, peer.asked = peer.taken, 0, None
            self.emit("history_done", peer.id, count)

    # --- тот, у кого просят ---
    def asked_history(self, peer, since, scope):
        if scope not in SCOPES:
            return
        if peer.id in self.verified:
            return self.give_history(peer.id, since, scope)
        peer.wanted = (since, scope)
        count, size = self.history_sizes(peer, since)[scope]
        self.emit("history_ask", peer.id, {"count": count, "size": size, "scope": scope})

    def give_history(self, pid, since=None, scope=None):
        peer = self.peers.get(pid)
        if peer is None:
            return
        if since is None:
            if getattr(peer, "wanted", None) is None:
                return
            since, scope = peer.wanted
        peer.wanted = None
        batch, weight = [], 0
        for message in self.history_items(peer, since, scope):
            item = self.wire(peer, message)
            path = message.get("path")
            if message.get("fid") and path and os.path.isfile(path):     # в том числе то, что прислал он сам
                stat = os.stat(path)
                offer = self.offers.setdefault(message["fid"], {"path": path, "key": message["fkey"], "peer": pid,
                                                                "peers": {pid},
                                                                "stamp": (stat.st_size, stat.st_mtime_ns)})
                offer["peers"].add(pid)
            size = len(item.get("data", "")) + len(item.get("text", "")) * 6 + 600
            if batch and weight + size > BATCH:
                self.post(peer, {"type": "history_part", "items": batch, "last": False})
                batch, weight = [], 0
            batch.append(item)
            weight += size
        self.post(peer, {"type": "history_part", "items": batch, "last": True})

    def refuse_history(self, pid):
        peer = self.peers.get(pid)
        if peer is not None:
            peer.wanted = None
            self.post(peer, {"type": "history_no"})

    def history_message(self, peer, value):
        """Входящее про историю. Возвращает ответ или None."""
        kind, now = value.get("type"), time.time()
        if kind == "histsize":
            return self.history_sizes(peer, float(value.get("since") or 0))
        if kind == "history":
            self.asked_history(peer, min(float(value.get("since") or 0), now), value.get("scope"))
        elif kind == "history_part":
            items = value.get("items")
            self.take_history(peer, items if isinstance(items, list) else [], value.get("last") is True)
        elif kind == "history_no" and getattr(peer, "asked", None) is not None:
            peer.asked = None
            self.emit("history_done", peer.id, -1)
        return None
