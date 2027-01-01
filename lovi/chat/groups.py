"""Группы и опросы. Отдельного сервера и общего ключа нет: каждое сообщение уходит каждому участнику по тому же
сквозному каналу, что и личное, с пометкой группы. Группа, как и переписка, живёт, пока открыта LOVI."""
import re
import secrets

MOST = 8                       # вместе с тобой
OPTIONS = 8                    # вариантов в опросе
GID = re.compile(r"g[0-9a-f]{16}\Z")


class Group:
    """Притворяется собеседником, чтобы переписка, поиск и список работали как обычно."""
    group = True
    burn, typing_at, verified = 0, 0.0, False

    def __init__(self, engine, gid, name, members):
        self.engine, self.id, self.name = engine, gid, name
        self.members = tuple(members)          # без меня
        self.log, self.unread, self.seen, self.gone, self.wipe = [], 0, set(), set(), set()
        self.nagged = set()

    def find(self, mid):
        return next((m for m in self.log if m["id"] == mid), None)

    def people(self):
        return [self.engine.peers[p] for p in self.members if p in self.engine.peers]

    def here(self):
        return [p for p in self.people() if p.online and "group" in p.can]

    @property
    def online(self):
        return bool(self.here())

    @property
    def can(self):
        """Что поймут все, кто сейчас в сети."""
        found = None
        for peer in self.here():
            found = set(peer.can) if found is None else found & set(peer.can)
        return tuple(found or ())


class Groups:
    """Часть движка про группы."""

    def chat(self, pid):
        return self.groups.get(pid) or self.peers.get(pid)

    def new_group(self, name, members):
        members = [p for p in dict.fromkeys(members) if p in self.peers][:MOST - 1]
        if not members:
            return None
        gid = "g" + secrets.token_hex(8)
        with self.lock:
            self.groups[gid] = Group(self, gid, name.strip()[:40] or "Группа", members)
        self.emit("people", gid, None)
        return gid

    def leave_group(self, gid):
        with self.lock:
            group = self.groups.pop(gid, None)
            if group:
                self.left.add(gid)
        if group:
            self.emit("people", gid, None)

    def tag(self, group):
        return {"id": group.id, "name": group.name, "members": [*group.members, self.id]}

    def spread(self, group, message):
        """Разослать сообщение всем, кто в сети."""
        here = group.here()
        for peer in here:
            item = self.wire(peer, message)
            item["group"] = self.tag(group)
            self.post(peer, {"type": "msg", "item": item}, message)
        return bool(here)

    def send_group(self, group, message):
        if not group.online:
            return None
        gid = group.id
        veiled = gid in self.veiled
        if veiled:
            from . import fmt
            if message["kind"] == "text":
                plain, spans = fmt.parse(message["text"])
                message["text"] = fmt.build(plain, dict(spans, spoil=[(0, len(plain))]))
            else:
                message["spoiler"] = True
        extra = self.extra.get(gid) or {}
        quoted = self.replying.pop(gid, None)
        if quoted and group.find(quoted):
            message["reply"] = quoted
        if extra.get("quiet"):
            message["quiet"] = True
        if extra:
            extra["used"] = True
        if self.forwarding:
            message["fwd"] = True
        message["group"] = gid
        self.add(group, message)
        self.spread(group, message)
        self.emit("changed", gid, message)
        return message

    def joined(self, peer, tag):
        """Группа из входящего сообщения: новая или уже знакомая. None — сообщение не берём."""
        gid = str(tag.get("id", ""))
        members = [str(p)[:64] for p in list(tag.get("members") or [])[:MOST]]
        if not GID.match(gid) or gid in self.left or self.id not in members or peer.id not in members:
            return None
        group = self.groups.get(gid)
        if group is None:
            if len(self.groups) >= 32:
                return None
            others = [p for p in dict.fromkeys(members) if p != self.id]
            group = self.groups[gid] = Group(self, gid, str(tag.get("name", "")).strip()[:40] or "Группа", others)
        return group if peer.id in group.members else None

    def receive_group(self, peer, item):
        with self.lock:
            group = self.joined(peer, item.get("group") or {})
        if group is None:
            return
        message = self.clean(item, False)
        message.update(group=group.id, who=peer.name, **{"from": peer.id})
        with self.lock:
            if group.find(message["id"]):
                return
            self.add(group, message)
            group.unread += 1
        if message.get("fid") and self.autofile and peer.id in self.verified:
            self.fetch(group.id, message["id"])
        self.emit("message", group.id, message)

    # --- опросы ---
    def send_poll(self, gid, question, options):
        group = self.groups.get(gid)
        rows = [{"t": str(o).strip()[:100]} for o in options if str(o).strip()][:OPTIONS]
        question = question.strip()[:200]
        if not group or not question or len(rows) < 2:
            return None
        return self.send(gid, self.compose("poll", title=question, items=rows, votes={}))

    def vote(self, gid, mid, row):
        """Нажатие на вариант: повторное по своему — снять голос."""
        group = self.groups.get(gid)
        message = group and group.find(mid)
        if not message or message["kind"] != "poll" or not 0 <= row < len(message["items"]) or not group.online:
            return False
        with self.lock:
            if message["votes"].get(self.id) == row:
                row = None
                message["votes"].pop(self.id)
            else:
                message["votes"][self.id] = row
        for peer in group.here():
            self.post(peer, {"type": "vote", "group": gid, "id": mid, "row": row})
        self.emit("changed", gid, message)
        return True

    def voted(self, peer, value):
        with self.lock:
            group = self.groups.get(str(value.get("group")))
            message = group and peer.id in group.members and group.find(str(value.get("id")))
            if not message or message["kind"] != "poll":
                return
            row = value.get("row")
            if row is None:
                message["votes"].pop(peer.id, None)
            elif type(row) is int and 0 <= row < len(message["items"]):
                message["votes"][peer.id] = row
        self.emit("changed", group.id, message)
