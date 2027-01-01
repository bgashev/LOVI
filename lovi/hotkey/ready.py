"""Готовые сценарии и хранение своих. Сценарий: {id, name, note, icon, on, when: {...}, steps: [...]}."""
import json
import os
import uuid

from .. import store
from ..dictate import keys
from . import steps as nodes, system

DAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


def key(combo):
    """«ctrl+alt+M» → как хранит общий модуль клавиш."""
    *mods, last = combo.split("+")
    return f"custom:{'+'.join(mods)}:{last}"


def by_keys(combo):
    return {"kind": "keys", "combo": key(combo) if combo else ""}


def s(what, /, **args):
    return {"do": what, **args}


# (раздел, ключ, имя, о чём, значок, клавиши, шаги)
READY = (
    ("system", "undo", "Откат", "Вернуть, что сделал сценарий", "undo", "ctrl+alt+Z", [s("undo")]),
    ("text", "accent", "Ударение", "Знак над выделенной буквой", "accent", "ctrl+alt+A", [s("accent")]),
    ("text", "bold", "Жирный", "Каждая программа по-своему", "bold", "ctrl+alt+B", [s("look", how="bold")]),
    ("text", "strike", "Зачеркнуть", "Даже в Instagram", "strike", "ctrl+alt+X", [s("look", how="strike")]),
    ("text", "layout", "Забыл раскладку", "ghbdtn станет «привет»", "swap", "ctrl+alt+L", [s("change", how="layout")]),
    ("text", "fix", "Сделай красиво", "Ошибки и стиль на месте", "ai", "ctrl+alt+E", [s("ai", how="fix", back=True)]),
    ("text", "answer", "Ответь за меня", "Черновик ответа на письмо", "ask", "ctrl+alt+Y", [s("take"), s("ai", how="reply", back=False), s("copy", text="{текст}"), s("say", text="Ответ в буфере, вставь его")]),
    ("text", "money", "Сумма прописью", "125 000 станет словами", "count", "ctrl+alt+U", [s("change", how="money")]),
    ("text", "pile", "Копилка", "Собрать куски из разных мест", "plus", "ctrl+alt+C", [s("collect")]),
    ("text", "contacts", "Достать телефоны", "Из любого текста в буфер", "phone", "ctrl+alt+K", [s("dig", what="phones")]),
    ("system", "work", "Рабочее место", "Программы и окна по местам", "wins", "ctrl+alt+W", [s("app", app=""), s("wait", seconds=3), s("place", spot="left", app=""), s("layout", saved=[]), s("notices", mode="off")]),
    ("system", "game", "Перед игрой", "Закроет лишнее, а после игры вернёт", "game", "app", [s("shut", apps=[], hard=False), s("waitapp", what="close", app=""), s("reopen")]),
    ("system", "hide", "Шапка-невидимка", "Спрятать всё, вторым нажатием вернуть", "eye", "ctrl+alt+H", [s("hide"), s("mute", what="sound", mode="on"), s("icons", mode="off"), s("second"), s("icons", mode="on"), s("mute", what="sound", mode="off"), s("show")]),
    ("system", "call", "Режим созвона", "Тишина, вторым нажатием обратно", "mic", "ctrl+alt+J", [s("notices", mode="off"), s("media", what="play"), s("volume", level=60), s("second"), s("notices", mode="on")]),
    ("system", "mic", "Микрофон", "Выключить в любой программе", "mic", "ctrl+alt+Q", [s("mute", what="mic", mode="switch")]),
    ("system", "split", "Два окна рядом", "Это слева, прошлое справа", "wins", "ctrl+alt+D", [s("place", spot="left", app=""), s("keys", combo="alt+tab"), s("wait", seconds=1), s("place", spot="right", app="")]),
    ("system", "night", "Спокойной ночи", "LOVI доделает, компьютер уснёт", "moon", "ctrl+alt+S", [s("afterlovi"), s("close", app=""), s("wait", seconds=5), s("sleep", act="sleep")]),
    ("system", "clean", "Генеральная уборка", "Загрузки по полкам, мусор вон", "broom", "", [s("sort", folder="~/Downloads"), s("sweep", bin=False)]),
    ("file", "order", "Новый заказ", "Имя, папки, шаблон", "dir", "ctrl+alt+N", [s("ask", question="Как зовут клиента?"), s("folders", tree="{дата-файл} {ответ}\n{дата-файл} {ответ}/Макет\n{дата-файл} {ответ}/Печать", folder="~/Desktop"), s("reveal", folder="")]),
    ("file", "deliver", "Сдать макет", "Свежий PDF лёгким и с датой", "press", "ctrl+alt+P", [s("newest", folder="~/Downloads", mask="*.pdf", count=1), s("press"), s("rename", name="{имя} {дата-файл}"), s("phone")]),
    ("file", "names", "Имена по порядку", "Выделенные файлы: 01, 02, 03", "save", "ctrl+alt+R", [s("picked"), s("ask", question="Общее имя?"), s("rename", name="{ответ} {номер}")]),
    ("lovi", "minus", "Ссылка в минус", "Из буфера сразу в минусовку", "mic", "ctrl+alt+M", [s("download", what="audio"), s("minus", keep="minus"), s("reveal", folder="")]),
    ("text", "translate", "Переведи", "Выделенное на русский, в буфер", "globe", "ctrl+alt+T", [s("take"), s("ai", how="to:ru", back=False), s("copy", text="{текст}"), s("say", text="Перевод в буфере")]),
    ("lovi", "send", "На телефон", "Выделенные файлы в Drop", "phone", "ctrl+alt+V", [s("picked"), s("phone")]),
    ("lovi", "video", "Скачать видео", "Ссылка из буфера, в папку", "down", "ctrl+alt+G", [s("download", what="video"), s("reveal", folder="")]),
    ("lovi", "mp3", "Ссылка в MP3", "Только звук из ролика", "mic", "ctrl+alt+O", [s("download", what="audio"), s("reveal", folder="")]),
    ("lovi", "cutout", "Убрать фон", "У выделенной картинки", "image", "ctrl+alt+F", [s("picked"), s("bg"), s("reveal", folder="")]),
    ("lovi", "bigger", "Увеличить фото", "Нейросетью, без каши", "image", "ctrl+alt+I", [s("picked"), s("up"), s("reveal", folder="")]),
    ("lovi", "speech", "Речь в текст", "Аудио или видео в документ", "text", "ctrl+alt+1", [s("picked"), s("transcribe"), s("reveal", folder="")]),
    ("lovi", "onepdf", "Всё в один PDF", "Выделенные файлы склеить", "file", "ctrl+alt+2", [s("picked"), s("glue"), s("reveal", folder="")]),
    ("lovi", "tojpg", "Сделать JPG", "Картинки в нужный формат", "swap", "ctrl+alt+3", [s("picked"), s("convert", format="JPG"), s("reveal", folder="")]),
    ("lovi", "shrink", "Сжать файлы", "Легче для отправки", "press", "ctrl+alt+4", [s("picked"), s("press"), s("reveal", folder="")]),
    ("lovi", "zip", "Архив в один клик", "Выделенное в ZIP", "dir", "ctrl+alt+5", [s("picked"), s("pack"), s("reveal", folder="")]),
)
SHELVES = (("text", "Текст", "text"), ("system", "Компьютер", "pc"), ("file", "Файлы", "dir"), ("lovi", "С LOVI", "bolt"))


def template(name):
    """Готовый сценарий новой копией."""
    for _, key_, title, note, icon, combo, steps in READY:
        if key_ == name:
            return tidy({"id": uuid.uuid4().hex[:10], "from": key_, "name": title, "note": note, "icon": icon, "on": True, "when": {"kind": "app", "app": ""} if combo == "app" else by_keys(combo), "steps": json.loads(json.dumps(steps))})
    raise KeyError(name)


def blank():
    return {"id": uuid.uuid4().hex[:10], "from": "", "name": "Мой сценарий", "note": "", "icon": "bolt", "on": True, "when": by_keys(""), "steps": []}


def when_of(value):
    """Чем запускать: незнакомое превращаем в пустое сочетание."""
    value = value if isinstance(value, dict) else {}
    kind = value.get("kind")
    if kind == "time":
        hour, _, minute = str(value.get("at", "")).partition(":")
        if hour.isdigit() and minute.isdigit() and int(hour) < 24 and int(minute) < 60:
            days = [d for d in value.get("days", ()) if d in range(7)]
            return {"kind": "time", "at": f"{int(hour):02d}:{int(minute):02d}", "days": sorted(set(days)) or list(range(7))}
    if kind == "file" and isinstance(value.get("folder"), str):
        return {"kind": "file", "folder": value["folder"], "mask": str(value.get("mask") or "*")}
    if kind == "app" and isinstance(value.get("app"), str):
        return {"kind": "app", "app": value["app"]}
    if kind == "words":
        return {"kind": "words"}
    combo = value.get("combo", "")
    return {"kind": "keys", "combo": combo if keys.custom(combo) else ""}


def tidy(one):
    return {"id": str(one.get("id") or uuid.uuid4().hex[:10]), "from": str(one.get("from", "")), "name": str(one.get("name") or "Мой сценарий")[:60], "note": str(one.get("note", ""))[:90],
            "icon": str(one.get("icon") or "bolt"), "on": bool(one.get("on", True)), "local": bool(one.get("local")),        # local: только этот компьютер, в облако не уходит
            "when": when_of(one.get("when")), "steps": nodes.check(one.get("steps"))}


def when_text(when):
    """Чем запускается, коротко."""
    kind = when["kind"]
    if kind == "time":
        days = when["days"]
        name = "каждый день" if len(days) == 7 else "по будням" if days == [0, 1, 2, 3, 4] else "по выходным" if days == [5, 6] else ", ".join(DAYS[d] for d in days)
        return f"{when['at']} {name}"
    if kind == "file":
        return f"{when['mask']} в «{os.path.basename(os.path.expanduser(when['folder']).rstrip('/')) or when['folder'] or 'папке'}»"
    if kind == "app":
        return f"Открылся {nodes.Step_name(when['app'])}" if when["app"] else "Не выбрано, что ждать"
    if kind == "words":
        return "Фразой в LOVI AI"
    found = keys.custom(when["combo"])
    return found[0] if found else "Клавиши не заданы"


def path():
    return store.data_dir() / "hotkey.json"


def spoken(settings):
    """Сочетание «Диктовки везде» в нашей записи; пусто, если она выключена."""
    if not settings.get("dictate_on"):
        return ""
    name = settings.get("dictate_key", "")
    return {"ctrl_space": key("ctrl+SPACE"), "ctrl_alt_space": key("ctrl+alt+SPACE"), "f9": "custom::F9"}.get(name, name)


def part(all_, settings):
    """«Ударение» раньше садилось на Ctrl+Alt+Пробел. Если там диктовка, пересаживаем на новую клавишу. True — поменяли."""
    old, new, done = key("ctrl+alt+SPACE"), template("accent")["when"]["combo"], False
    for one in all_:
        if (one["from"] == "accent" and one["when"].get("combo") == old == spoken(settings)
                and not any(o["when"].get("combo") == new for o in all_)):
            one["when"], done = by_keys("ctrl+alt+A"), True
    return done


def load():
    try:
        saved = json.loads(path().read_text(encoding="utf-8"))
        made = [tidy(one) for one in saved if isinstance(one, dict)]
        for one in made:                    # раньше эти двое звались длиннее
            one["name"] = {"Жирный везде": "Жирный", "Зачеркнуть везде": "Зачеркнуть"}.get(one["name"], one["name"])
        return made
    except (OSError, ValueError, TypeError):
        return []


def save(all_):
    spare = path().with_suffix(".new")
    spare.write_text(json.dumps(all_, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(spare, path())


def works_here(one):
    """Какие шаги на этой системе не пойдут."""
    return [] if system.WINDOWS else [n for n, step in enumerate(one["steps"]) if nodes.STEPS[step["do"]].windows]
