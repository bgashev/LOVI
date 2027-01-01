"""Что стоит в доке и как он выглядит. Всё лежит в одном файле, испорченное читается как обычное."""
import json
import os
import re
import shutil
import uuid
from urllib.parse import urlparse

from .. import store

FILE, MOST = "dock.json", 60
STYLES = (("glass", "Стекло"), ("black", "Чёрный"), ("isles", "Острова"), ("line", "Линия"))
PLACES = (("l", "Слева"), ("t", "Сверху"), ("b", "Снизу"), ("r", "Справа"))
HOVERS = (("zoom", "Лупа"), ("lift", "Волна"), ("glow", "Свет"), ("calm", "Спокойно"))
STARTS = (("hop", "Прыжок"), ("drop", "Капля"), ("ring", "Кольцо"), ("echo", "Эхо"))
MARKS = (("dot", "Точка"), ("bar", "Черта"), ("glow", "Свечение"), ("frame", "Рамка"))
WILDS = (("", "Обычный"), ("lava", "Лава"), ("rope", "Верёвка"), ("water", "Аквариум"), ("space", "Невесомость"), ("neon", "Неон"),
         ("capsule", "Капсула"), ("slider", "Бегунок"), ("outline", "Контур"), ("horizon", "Горизонт"), ("dots", "Точки"), ("lens", "Линза"), ("string", "Струна"), ("light", "Свет"), ("fold", "Складка"), ("arc", "Дуга"), ("focus", "Фокус"),
         ("notch", "Вырез"), ("sharp", "Резкость"), ("negative", "Негатив"))      # живут снизу и сверху
THEMES = (("dark", "Тёмный"), ("light", "Светлый"), ("auto", "Как в Windows"))
SHOWS = (("always", "Всегда"), ("big", "Кроме развёрнутых окон"), ("desk", "Только на рабочем столе"))
SIGNS = (("", "Как есть"), ("line", "Линия"), ("duo", "Два тона"), ("own", "Свой цвет"), ("tile", "Плитка"))      # перерисованные значки
CHOICE = {"sign": SIGNS, "wild": WILDS, "theme": THEMES, "show": SHOWS, "style": STYLES, "pos": PLACES, "hover": HOVERS, "launch": STARTS, "mark": MARKS}
RANGE = {"size": (34, 80, 52), "gap": (2, 24, 9), "power": (10, 100, 60), "rise": (0, 300, 10), "along": (0, 100, 50),
         "round": (0, 100, 68), "clear": (0, 100, 54), "edge": (0, 100, 38), "shade": (0, 100, 0), "pad": (4, 26, 10)}
TONES = {"tint": "", "lava": "#F0703F"}              # цвет подложки (пусто — без цвета) и цвет лавы
# по умолчанию: ничего чужого не прячем и ничего не делаем с файлами
FLAGS = {"on": False, "hide": False, "bar": False, "room": True, "prev": True, "name": True, "badge": True, "keys": False, "file": False, "mono": False, "others": True,
         "anyway": False, "top": True, "media": False, "down": True, "clock": False, "bin": True}
BLOCKS = ("media", "down", "clock", "bin")
KINDS = ("app", "file", "folder", "site", "tool", "gap")


def usual():
    return {**{k: v[0][0] for k, v in CHOICE.items()}, "pos": "b", "show": "big", **{k: v[2] for k, v in RANGE.items()}, **FLAGS, **TONES, "screen": "", "items": []}


def light(state):
    """Светлая ли подложка: по выбору или как в Windows."""
    if state["theme"] == "auto":
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light
    return state["theme"] == "light"


def slab(state):
    """Цвет подложки: тема и выбранный оттенок."""
    from PySide6.QtGui import QColor
    day = light(state)
    if state["tint"]:
        c = QColor(state["tint"])
        return QColor(*(round(v + (255 - v) * .70) if day else round(v * .34) for v in (c.red(), c.green(), c.blue())))
    if state["style"] == "black":
        return QColor("#FDFBF7" if day else "#0B0B0C")
    return QColor(250, 247, 242) if day else QColor(22, 21, 26)


def radius(state, w, h):
    """Скругление: 0 — прямые углы, 100 — капсула."""
    return min(w, h) * .5 * state["round"] / 100


def one(kind, path="", name="", target="", args=""):
    return {"id": uuid.uuid4().hex[:8], "k": kind, "path": str(path), "name": str(name)[:80], "target": str(target), "args": str(args)[:400]}


def tidy(raw):
    made = usual()
    if not isinstance(raw, dict):
        return made
    for key, table in CHOICE.items():
        if raw.get(key) in dict(table):
            made[key] = raw[key]
    for key, (low, high, _) in RANGE.items():
        if isinstance(raw.get(key), (int, float)) and not isinstance(raw[key], bool):
            made[key] = int(max(low, min(high, raw[key])))
    for key in FLAGS:
        if isinstance(raw.get(key), bool):
            made[key] = raw[key]
    for key in TONES:
        if isinstance(raw.get(key), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", raw[key]):
            made[key] = raw[key]
    if made["wild"] and made["pos"] not in ("b", "t"):
        made["pos"] = "b"
    made["screen"] = str(raw.get("screen", ""))[:80]
    seen = set()
    for item in raw.get("items") if isinstance(raw.get("items"), list) else []:
        if isinstance(item, dict) and item.get("k") in KINDS and (item.get("path") or item["k"] == "gap"):
            clean = {**one(item["k"], item.get("path", ""), item.get("name", ""), item.get("target", ""), item.get("args", "")), "id": str(item.get("id") or uuid.uuid4().hex[:8])[:16]}
            if item.get("sg") in ("letter", "same"):
                clean["sg"] = item["sg"]
            if clean["id"] not in seen and len(made["items"]) < MOST:
                seen.add(clean["id"])
                made["items"].append(clean)
    return made


def path():
    return store.data_dir() / FILE


def load():
    try:
        return tidy(json.loads(path().read_text(encoding="utf-8")))
    except (OSError, ValueError, RecursionError):
        return usual()


def save(state):
    part = path().with_suffix(".part")
    part.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    part.replace(path())


def links():
    """Свои копии ярлыков: человек может стереть ярлык со стола, а в доке он останется."""
    box = store.data_dir() / "dock"
    box.mkdir(parents=True, exist_ok=True)
    return box


def pinned(place, resolve=lambda p: ""):
    """Файл, папка, программа, ярлык или ссылка → запись дока. None — закрепить нечего."""
    place = str(place).strip()
    if place.lower().startswith(("http://", "https://")):
        host = urlparse(place).netloc.removeprefix("www.")
        return one("site", place, host.split(":")[0]) if host else None
    if not os.path.exists(place):
        return None
    stem, ext = os.path.splitext(os.path.basename(os.path.normpath(place)))
    ext = ext.lower()
    if ext in (".lnk", ".url"):
        target = resolve(place) if ext == ".lnk" else ""
        copy = links() / f"{uuid.uuid4().hex[:10]}{ext}"
        try:
            shutil.copyfile(place, copy)
        except OSError:
            copy = place
        return one("folder" if target and os.path.isdir(target) else "app", copy, stem, target)
    if os.path.isdir(place) and ext != ".app":
        return one("folder", place, os.path.basename(os.path.normpath(place)) or place, place)
    if ext in (".exe", ".app", ".bat", ".cmd", ".msc"):
        return one("app", place, stem, place)
    return one("file", place, os.path.basename(place), place)


def same(a, b):
    """Одно и то же место: второй раз не закрепляем, а переносим."""
    where = lambda i: os.path.normcase(i["target"] or i["path"])
    return a["k"] == b["k"] and where(a) == where(b) and a["args"] == b["args"] and a["k"] != "gap"


def forget(item):
    """Открепили: свою копию ярлыка убираем."""
    if item["path"].startswith(str(links())):
        try:
            os.remove(item["path"])
        except OSError:
            pass
