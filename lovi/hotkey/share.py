"""Сценарии и сокращения на всех компьютерах человека, в том числе когда один на Windows, а другой на Mac.

Общее у сценария: шаги, настройки, клавиши. Своё у каждого компьютера: включён ли, где лежит папка, какая программа,
как расставлены окна. Папки внутри домашней («~/Downloads») одинаковы везде, программу второй компьютер ищет у себя
по имени, остальное человек один раз указывает на месте, и чужой выбор это не трогает.

Набор лежит на сервере одной сжатой строкой. Номер набора приходит вместе с обычной отметкой «я в сети», поэтому
лишних запросов нет: скачиваем, только когда номер вырос, отправляем через 15 секунд после последней правки."""
import base64
import json
import os
import re
import time
import uuid
import zlib

from PySide6.QtCore import QObject, QTimer, Signal

from .. import nearby, store
from ..account import api, later, session
from . import ready, short, steps as nodes, system

WAIT, OLD = 15_000, 90 * 86400
RISKY = {"command", "keys", "kill", "shut", "sleep", "trash", "sort", "sweep"}          # с такими шагами сценарий приходит выключенным
ALIAS = (("проводник", "explorer", "finder"), ("блокнот", "notepad", "textedit"), ("калькулятор", "calculator"), ("почта", "mail"), ("терминал", "windows terminal", "terminal"),
         ("google chrome", "chrome"), ("microsoft word", "word", "winword"), ("microsoft excel", "excel"), ("microsoft powerpoint", "powerpoint", "powerpnt"),
         ("яндекс", "yandex", "yandex browser", "яндекс браузер"), ("telegram", "telegram desktop"), ("adobe photoshop", "photoshop"), ("adobe illustrator", "illustrator"))


def path():
    return store.data_dir() / "hotkey_share.json"


def plain(name):
    """Имя программы для сравнения: без «.app», года и знаков."""
    name = re.sub(r"\.(lnk|exe|app|url)$", "", os.path.basename(name.replace("\\", "/").rstrip("/")), flags=re.I).lower()
    return " ".join(re.sub(r"\b(20\d\d|x64|64-bit|\d+(\.\d+)*|cc)\b|[()®™]", " ", name).split())


def names(name):
    mine = plain(name)
    return {mine} | next((set(row) for row in ALIAS if mine in row), set())


def find_app(name, listed):
    """Путь к программе с таким именем на этом компьютере или пусто."""
    want = names(name)
    found = [(title, at) for title, at in listed if names(title) & want]
    return found[0][1] if found else ""


def homed(value):
    """Путь внутри домашней папки → «~/…», одинаковый в обеих системах; чужой путь → None."""
    clean = value.replace("\\", "/")
    home = os.path.expanduser("~").replace("\\", "/").rstrip("/")
    if clean.startswith("~") or "{" in clean[:1]:
        return clean
    if clean.lower() == home.lower() or clean.lower().startswith(home.lower() + "/"):
        return "~" + clean[len(home):]
    return None


# --- одно значение: в общий вид и обратно ---
def out(kind, value, was, here):
    """was — прежнее общее значение: в нём ответы других компьютеров, их бережём."""
    others = {k: v for k, v in (was.get("by") or {}).items() if k != here["id"]} if isinstance(was, dict) else {}
    if kind == "layout":
        return {"by": {**others, **({here["id"]: len(value)} if value else {})}}
    if kind == "command":
        others = {k: v for k, v in (was.get("os") or {}).items() if k != here["os"]} if isinstance(was, dict) else {}
        return {"os": {**others, **({here["os"]: value} if value else {})}}
    if kind == "app":
        if not value and not others:
            return ""
        name = nodes.Step_name(value.replace("\\", "/")) if value else was.get("name", "")
        return {"name": name, "by": {**others, **({here["id"]: value} if value else {})}}
    same = homed(value) if value else ""
    if same is not None and (same or not others):
        return same
    return {"by": {**others, **({here["id"]: value} if value else {})}}


def into(kind, value, mine, here, apps):
    """Общее значение → то, с чем работает этот компьютер. mine — что стоит здесь сейчас."""
    if kind == "layout":
        return mine if isinstance(mine, list) else []
    if kind == "command":
        return str((value.get("os") or {}).get(here["os"], "")) if isinstance(value, dict) else ""
    if not isinstance(value, dict):
        return str(value or "")
    if here["id"] in (value.get("by") or {}):               # своё берём из своего файла, а не из сети
        return mine if isinstance(mine, str) and mine else str(value["by"][here["id"]]) if kind == "path" else find_app(value.get("name", ""), apps())
    return find_app(str(value.get("name", "")), apps()) or str(value.get("name", ""))[:80] if kind == "app" else ""


def kinds(do):
    """{настройка: что в ней своё}."""
    found = {name: {"folder": "path", "file": "path", "app": "app", "layout": "layout"}.get(sort) for name, _, sort, *_ in nodes.STEPS[do].fields}
    if do == "command":
        found["line"] = "command"
    return {k: v for k, v in found.items() if v}


def pack(one, was, here):
    """Сценарий → общий вид."""
    old = {s.get("sid"): s for s in (was or {}).get("steps", [])}
    steps = []
    for step in one["steps"]:
        step.setdefault("sid", uuid.uuid4().hex[:6])
        own, before = kinds(step["do"]), old.get(step["sid"], {})
        steps.append({k: out(own[k], v, before.get(k), here) if k in own else v for k, v in step.items()})
    when, before = dict(one["when"]), (was or {}).get("when", {})
    for name, kind in (("folder", "path"), ("app", "app")):
        if name in when:
            when[name] = out(kind, when[name], before.get(name), here)
    return {"name": one["name"], "note": one["note"], "icon": one["icon"], "from": one["from"], "when": when, "steps": steps}


def unpack(name, item, mine, here, apps):
    """Общий вид → сценарий для этого компьютера. mine — каким он был здесь."""
    old = {s.get("sid"): s for s in (mine or {}).get("steps", [])}
    steps = []
    for step in item.get("steps", [])[:20]:
        if not isinstance(step, dict) or step.get("do") not in nodes.STEPS:
            continue                                        # шаг из более новой версии
        own, before = kinds(step["do"]), old.get(step.get("sid"), {})
        steps.append({k: into(own[k], v, before.get(k), here, apps) if k in own else v for k, v in step.items()})
    when, now = dict(item.get("when") or {}), (mine or {}).get("when", {})
    for field, kind in (("folder", "path"), ("app", "app")):
        if field in when:
            when[field] = into(kind, when[field], now.get(field), here, apps)
    made = ready.tidy({"id": name, **{k: item.get(k) for k in ("name", "note", "icon", "from")}, "when": when, "steps": steps})
    lacks = needs(made, item, here, apps)
    # включённый остаётся включённым, пока ему всего хватает: новый шаг с программой, которой тут нет, выключит
    made["on"] = bool(mine["on"]) and not worse(mine, made) and not (lacks and lacks != needs(mine, item, here, apps)) if mine else not (risky(made) or made["when"]["kind"] not in ("keys", "words") or lacks)
    return made


def risky(one):
    return [s for s in one["steps"] if s["do"] in RISKY or s["do"] == "site" and re.search(r"(?mi)^\s*(?!https?:|mailto:|tel:)[a-z][a-z0-9+.-]*:(?!\d)", s.get("url", ""))]


def worse(was, now):
    """Стал опаснее, чем тот, который человек здесь включал."""
    bare = lambda one: [{k: v for k, v in s.items() if k != "sid"} for s in risky(one)]
    return any(s not in bare(was) for s in bare(now)) or now["when"]["kind"] != was["when"]["kind"] and now["when"]["kind"] not in ("keys", "words")


def needs(one, item, here, apps):
    """Чего сценарию не хватает на этом компьютере: [(номер шага или -1, что сделать)]."""
    found = []
    parts = [(-1, one["when"], (item or {}).get("when", {}), {"folder": "path", "app": "app"})]
    wire = {s.get("sid"): s for s in (item or {}).get("steps", [])}
    parts += [(n, s, wire.get(s.get("sid"), {}), kinds(s["do"])) for n, s in enumerate(one["steps"]) if here["os"] == "Windows" or not nodes.STEPS[s["do"]].windows]
    for n, own, shared, table in parts:
        for name, kind in table.items():
            value, there = own.get(name), shared.get(name)
            if name not in own or not isinstance(there, dict):
                continue
            if kind == "path" and not value and there.get("by"):
                found.append((n, "выбери папку" if name == "folder" else "выбери файл"))
            elif kind == "layout" and not value and there.get("by"):
                found.append((n, "запомни окна"))
            elif kind == "command" and not value and there.get("os"):
                found.append((n, f"впиши команду для {here['os'] == 'macOS' and 'Mac' or here['os']}"))
            elif kind == "app" and value and not re.search(r"[\\/]", value) and not find_app(value, apps()):
                found.append((n, f"нет программы {value}"))
    return found


def skipped(one, os_):
    """Шаги, которых в этой системе не бывает."""
    return [] if os_ == "Windows" else [nodes.STEPS[s["do"]].title for s in one["steps"] if nodes.STEPS[s["do"]].windows]


def hint(shared, name, devices, here):
    """Что стоит в этой настройке на других компьютерах: [(компьютер, значение)]."""
    value = shared.get(name) if isinstance(shared, dict) else None
    if not isinstance(value, dict):
        return []
    known = {d.id: d.name for d in devices}
    return [(known[k], str(v)) for k, v in (value.get("by") or {}).items() if k != here["id"] and k in known]


class Share(QObject):
    turned = Signal()                       # пришло новое или поменялось состояние

    def __init__(self, service):
        super().__init__(service)
        self.service, self.host = service, service.host
        self.busy, self.line, self.checked = False, "", -1e9
        self.listed, self.took = None, {}
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(WAIT)
        self.wait.timeout.connect(self.push)
        try:
            self.state = {**self.empty(), **json.loads(path().read_text("utf-8"))}
        except (OSError, ValueError, TypeError):
            self.state = self.empty()
        service.edited.connect(self.edited)

    @staticmethod
    def empty():
        return {"rev": 0, "user": "", "items": {}, "gone": {}, "dirty": False, "skip": []}         # skip: из облака, но на этом компьютере убраны

    # --- состояние ---
    @property
    def on(self):
        return bool(self.host.settings.get("hotkey_share", False))

    @property
    def here(self):
        links = getattr(self.host, "devices", None)
        return {"id": links.ident if links else str(self.host.settings.get("nearby_id") or "this"), "os": nearby.system()}

    def devices(self):
        links = getattr(self.host, "devices", None)
        return links.order() if links else []

    def apps(self):
        if self.listed is None:
            self.listed = system.installed()
        return self.listed

    def turn(self, on):
        """Включает человек, на каждом компьютере сам. False — сначала нужен вход."""
        if on and not session.signed_in():
            return False
        self.host.settings["hotkey_share"] = bool(on)
        store.save_settings(self.host.settings)
        if on:
            user = (session.who() or {}).get("id") or ""
            if self.state["user"] != user:                  # другой человек: чужой набор не продолжаем
                self.state = {**self.empty(), "user": user}
            self.note()
            self.pull()
        else:
            self.wait.stop()
        self.turned.emit()
        return True

    def allowed(self):
        if not self.on or not session.signed_in():
            return False
        if self.state["user"] != (session.who() or {}).get("id"):
            self.host.settings["hotkey_share"] = False      # вошёл кто-то другой: пусть решит сам
            store.save_settings(self.host.settings)
            self.turned.emit()
            return False
        return True

    def keep(self):
        try:
            spare = path().with_suffix(".new")
            spare.write_text(json.dumps(self.state, ensure_ascii=False), "utf-8")
            os.replace(spare, path())
        except OSError:
            pass

    # --- что поменял человек ---
    def note(self):
        """Сравнить нынешнее с общим. True — есть что отправить. Включение и выключение сюда не попадает: оно своё у каждого."""
        now, items, seen, new = round(time.time()), self.state["items"], set(), False
        for one in self.service.all:
            if one["local"]:                                # живёт только здесь: в облаке его быть не должно
                continue
            if one["id"] in self.state["gone"]:             # вернули в облако: прежняя отметка об удалении больше не в силе
                now = max(now, self.state["gone"].pop(one["id"]) + 1)
            was = items.get(one["id"])
            made = pack(one, was and was["v"], self.here)
            seen.add(one["id"])
            if was is None or was["v"] != made:
                items[one["id"]] = {"k": "keys", "at": now, "v": made}
                new = True
        for one in self.service.short:
            made = {k: one[k] for k in ("key", "text", "note")}
            seen.add(one["id"])
            if items.get(one["id"], {}).get("v") != made:
                items[one["id"]] = {"k": "short", "at": now, "v": made}
                new = True
        for name in [n for n in items if n not in seen and n not in self.state["skip"]]:
            del items[name]
            self.state["gone"][name] = now
            new = True
        if new:
            self.state["dirty"] = True
            ready.save(self.service.all)                    # у шагов появились постоянные имена
        self.keep()
        return new

    # --- где живёт сценарий ---
    def place(self, name, cloud):
        """Только здесь или в облаке. Возвращает False, если для облака сначала нужен вход."""
        one = self.service.find(name)
        if cloud and not self.on:
            for other in self.service.all:                  # облако включают ради этого сценария: остальные пусть остаются дома
                other["local"] = other["id"] != name
            if not self.turn(True):
                for other in self.service.all:
                    other["local"] = False
                return False
        one["local"] = not cloud
        self.service.put(one)
        self.turned.emit()
        return True

    def hide(self, name):
        """Убрать с этого компьютера, а в облаке и на остальных оставить."""
        self.state["skip"] = [*self.state["skip"], name]
        self.keep()
        self.service.drop(name)

    def hidden(self):
        """[(ключ, сценарий)]: в облаке есть, здесь убраны."""
        if not self.on:
            return []
        items = self.state["items"]
        self.state["skip"] = [n for n in self.state["skip"] if n in items]
        return [(n, items[n]["v"]) for n in self.state["skip"]]

    def bring(self, name):
        self.state["skip"] = [n for n in self.state["skip"] if n != name]
        self.keep()
        self.apply()

    def edited(self):
        if self.allowed() and self.note():
            self.wait.start()

    # --- слияние ---
    def merge(self, theirs):
        """Побеждает поздняя правка каждого сценария по отдельности; ответы компьютеров о папках и программах складываются."""
        items, gone = self.state["items"], self.state["gone"]
        for name, at in (theirs.get("gone") or {}).items():
            gone[name] = max(at, gone.get(name, 0))
        for name, item in (theirs.get("items") or {}).items():
            if not isinstance(item, dict) or not isinstance(item.get("v"), dict):
                continue
            mine = items.get(name) or self.twin(name, item)
            if mine is not None and mine["at"] > item["at"]:
                item = {**mine, "v": both(mine["v"], item["v"])}
            elif mine is not None:
                item = {**item, "v": both(item["v"], mine["v"])}
            items[name] = item
        for name in [n for n, item in items.items() if gone.get(n, 0) >= item["at"]]:
            del items[name]
        self.state["gone"] = {n: at for n, at in gone.items() if time.time() - at < OLD and n not in items}

    def twin(self, name, item):
        """Тот же готовый сценарий, добавленный на обоих компьютерах до знакомства: второй такой же не нужен."""
        if self.state["rev"] or item.get("k") != "keys" or not item["v"].get("from"):
            return None
        same = lambda v: (v["from"], v["when"], [{k: x for k, x in s.items() if k != "sid"} for s in v["steps"]])
        for old, mine in list(self.state["items"].items()):
            if mine["k"] == "keys" and same(mine["v"]) == same(item["v"]):
                self.took[name] = self.service.find(old)
                return self.state["items"].pop(old)
        return None

    def apply(self):
        """Общий набор → сюда. Порядок и включение остаются своими."""
        mine = {one["id"]: one for one in self.service.all}
        shorts = {one["id"]: one for one in self.service.short}
        fresh, pieces = {}, {}
        for name, item in self.state["items"].items():
            if item["k"] == "short":
                pieces[name] = short.tidy({**item["v"], "id": name, "on": shorts.get(name, {}).get("on", True)})
                continue
            if name in self.state["skip"]:
                continue
            old = mine.get(name) or self.took.get(name)
            fresh[name] = unpack(name, item["v"], old, self.here, self.apps)
        fresh.update({n: one for n, one in mine.items() if one["local"]})
        order = [n for n in mine if n in fresh]
        self.took = {}
        self.service.all = [fresh[n] for n in fresh if n not in order] + [fresh[n] for n in order]
        order = [n for n in shorts if n in pieces]
        self.service.short = [pieces[n] for n in pieces if n not in order] + [pieces[n] for n in order]
        ready.save(self.service.all)
        short.save(self.service.short)
        self.service.listen()
        self.service.sync_layout()
        self.turned.emit()

    # --- сервер ---
    def news(self, rev):
        """Номер набора пришёл вместе с отметкой или от другого компьютера."""
        if self.allowed():
            if rev != self.state["rev"]:
                self.pull()
            elif self.state["dirty"]:
                self.push()

    def glance(self):
        """Открыли HotKey: не чаще раза в минуту узнать, нет ли нового."""
        if self.allowed() and time.monotonic() - self.checked > 60:
            self.pull()

    def seal(self):
        links = getattr(self.host, "devices", None)
        return links.seal.box if links and links.seal else None

    def pull(self):
        self.talk(None)

    def push(self):
        if self.allowed() and self.state["dirty"]:
            self.talk({k: self.state[k] for k in ("items", "gone")})

    def talk(self, body, tries=3):
        box = self.seal()
        if self.busy or box is None:                        # ключа ещё нет: придёт с первой отметкой, тогда и позовут
            return
        self.busy, self.checked = True, time.monotonic()
        sent = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True) if body is not None else None
        said = {"p_rev": self.state["rev"], "p_body": box.encrypt(zlib.compress(sent.encode(), 9)).decode() if sent is not None else None}

        def done(answer, error):
            self.busy = False
            if error or not isinstance(answer, dict):
                self.line = "Нет связи, отправлю позже"
                if self.state["dirty"]:
                    self.wait.start(10 * WAIT)
                return self.turned.emit()
            self.line = ""
            self.wait.setInterval(WAIT)
            if answer.get("ok"):
                self.state.update(rev=answer["rev"], dirty=False)
                self.keep()
                links = getattr(self.host, "devices", None)
                if links:
                    links.say({"t": "keys", "rev": answer["rev"]})
                if self.note():                             # пока отправляли, человек правил дальше
                    self.wait.start()
                return self.turned.emit()
            if answer.get("body"):
                try:
                    theirs = json.loads(zlib.decompress(box.decrypt(answer["body"].encode())))
                except Exception:
                    self.line = "Общий набор не прочитался"
                    return self.turned.emit()
                self.note()
                before = json.dumps(self.state["items"], sort_keys=True)
                self.merge(theirs)
                self.state["rev"] = answer["rev"]
                self.state["dirty"] = json.dumps({"i": self.state["items"], "g": sorted(self.state["gone"])}, sort_keys=True) != json.dumps({"i": theirs.get("items"), "g": sorted(theirs.get("gone") or {})}, sort_keys=True)
                self.keep()
                if json.dumps(self.state["items"], sort_keys=True) != before or self.took:
                    self.apply()
            elif answer.get("rev") == 0:
                self.state.update(rev=0, dirty=bool(self.state["items"]))
            if self.state["dirty"] and tries:
                return self.talk({k: self.state[k] for k in ("items", "gone")}, tries - 1)
            self.keep()
            self.turned.emit()
        later.run(self, lambda: api.call("POST", "/rest/v1/rpc/lovi_keys", said, session.token()), done)

    # --- для экрана ---
    def places(self, one):
        """[(имя компьютера, система, строка, всё ли хорошо)]"""
        item = (self.state["items"].get(one["id"]) or {}).get("v")
        rows, here = [], self.here
        for d in self.devices():
            os_ = here["os"] if d.me else d.os
            gone = skipped(one, os_)
            wants = needs(one, item, here, self.apps) if d.me else other_needs(item, d)
            line = wants[0][1][:1].upper() + wants[0][1][1:] if wants else f"Пропустит: {', '.join(gone).lower()}" if gone else "Всё работает"
            rows.append((("Этот · " if d.me else "") + d.name, os_, line, not wants))
        return rows


def other_needs(item, d):
    """Чего не хватает другому компьютеру, насколько это видно отсюда."""
    found = []
    for n, part in enumerate([(item or {}).get("when", {}), *(item or {}).get("steps", [])], -1):
        if n >= 0 and d.os != "Windows" and nodes.STEPS.get(part.get("do")) and nodes.STEPS[part["do"]].windows:
            continue
        for name, value in part.items():
            if isinstance(value, dict) and "name" not in value:
                if value.get("os") and d.os not in value["os"]:
                    found.append((n, "нужна своя команда"))
                elif value.get("by") and d.id not in value["by"]:
                    found.append((n, "нужно запомнить окна" if name == "saved" else "нужно выбрать папку"))
    return found


def both(win, lose):
    """Победившая правка, дополненная тем, что про себя рассказали другие компьютеры."""
    if "steps" not in win or "steps" not in lose:
        return win
    old = {s.get("sid"): s for s in lose["steps"]}

    def mix(a, b):
        made = dict(a)
        for name, value in a.items():
            for part in ("by", "os"):
                if isinstance(value, dict) and isinstance(b.get(name), dict) and part in value:
                    made[name] = {**made[name], part: {**(b[name].get(part) or {}), **value[part]}}
        return made
    return {**win, "when": mix(win["when"], lose["when"]) if win["when"].get("kind") == lose["when"].get("kind") else win["when"],
            "steps": [mix(s, old.get(s.get("sid"), {})) for s in win["steps"]]}


def wake(service):
    if getattr(service, "together", None) is None:
        service.together = Share(service)
    return service.together
