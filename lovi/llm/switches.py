"""Тумблеры инструментов для чата: включить, выключить и знать, что сейчас работает.

Фраза разбирается без модели (parse). Состояние читается из настроек и уже созданных страниц —
ничего не поднимая ради вопроса. Locker из чата только запирает: открыть можно лишь с PIN в окне."""
import re
import sys

TOOLS = {  # ключ: (имя, как его зовут)
    "qwerty": ("QWERTY", r"qwerty|кверти|авто(?:переключени|исправлени)\w* раскладк\w*"),
    "visor": ("Visor", r"visor|визор\w*|управлени\w* (?:рукой|жестами)"),
    "clicker": ("Clicker", r"(?:авто)?кликер\w*|(?:auto)?clicker"),
    "locker": ("Locker", r"locker|локер\w*|замк?[иа] на (?:папк|файл)\w*"),
    "dock": ("Dock", r"dock|док(?:[ -]панель)?(?![а-я])"),
    "widget": ("Виджеты", r"виджет\w*|widgets?"),
}
if sys.platform == "darwin":
    del TOOLS["dock"]             # у Mac свой Dock
ON, OFF = "включи|запусти|верни", "выключи|отключи|останови|убери|спрячь"
_LEAD = r"\s*(?:(?:ну|а|и|теперь|пожалуйста|бро|слушай)[\s,]+)*"
_FILL = r"(?:(?:мне|мой|мои|этот|эти|все|снова|опять|на столе)\s+)*"
_TAIL = r"(?:[\s,]+(?:снова|опять|на столе|пожалуйста|плиз))*[\s.!]*$"
SHOW = re.compile(_LEAD + r"(?:открой|покажи)(?:те)?\s+" + _FILL + r"(?P<name>[\w -]+?)" + _TAIL)
LOCK = re.compile(_LEAD + r"(?:запри|закрой на замок|заблокируй)(?:\s+(?:все|всё|мои|открытые|папки|файлы))+" + _TAIL)
HELD = re.compile(_LEAD + r"(?:(?:что|какие (?:папки|файлы))\s+(?:у меня\s+)?(?:сейчас\s+)?(?:заперт\w*|в locker|в локере|открыт\w+ в (?:locker|локере))"
                  r"|(?:покажи )?(?:мои )?(?:запертые (?:папки|файлы)|запертое))[\s?.!]*$")
SCRIPTS = re.compile(_LEAD + r"(?:(?:покажи|выведи)\s+)?(?:(?:все|мои)\s+)?(?:мои сценарии|все сценарии|какие (?:у меня )?(?:есть )?сценарии(?: у меня)?(?: есть)?)[\s?.!]*$")
STATE = re.compile(_LEAD + r"(?:что|какие (?:инструменты|функции))\s+(?:у (?:меня|тебя|нас)\s+)?(?:сейчас\s+)?"
                   r"(?:включен[оы]?|работает|работают|активн\w+)(?:\s+(?:в lovi|сейчас|в фоне))*[\s?.!]*$")


def parse(text):
    """{tool, on} для тумблера, {} для «что включено», None — не про это."""
    text = text.lower().replace("ё", "е")
    if STATE.match(text):
        return {}
    if HELD.match(text):
        return {"tool": "locker", "on": "show"}
    if LOCK.match(text):
        return {"tool": "locker", "on": "on"}
    for key, (_, names) in TOOLS.items():
        found = re.match(_LEAD + rf"(?P<verb>{ON}|{OFF})(?:те)?\s+{_FILL}(?:{names})" + _TAIL, text)
        if found:
            return {"tool": key, "on": "on" if re.fullmatch(ON, found["verb"]) else "off"}
    return None


def shown(text):
    """«Открой визор» → ключ инструмента: открыть окно, ничего не переключая."""
    found = SHOW.match(text.lower().replace("ё", "е"))
    return next((k for k, (_, names) in TOOLS.items() if found and re.fullmatch(names, found["name"])), "")


def named(key, said):
    """Человек сам назвал инструмент: без этого модель камеру и клики не включает."""
    said = said.lower().replace("ё", "е")
    return bool(re.search(TOOLS[key][1], said)) or bool(key == "locker" and re.search(r"запри|замок|заблокируй", said))


def state(host, key):
    """True / False / None (не узнать, не поднимая инструмент)."""
    settings = getattr(host, "settings", None) or {}
    pages = getattr(getattr(host, "tools", None), "pages", {})
    if key == "qwerty":
        return bool(settings.get("hotkey_layout"))
    if key == "visor":
        from ..visor import engine
        return bool(engine._shared is not None and engine._shared.on and not engine._shared.borrowed)
    if key == "clicker":
        page = pages.get("clicker")
        return bool(page is not None and page.runner.on)
    if key == "dock":
        from ..dock import shelf
        dock = getattr(host, "dock", None)
        return bool((dock.state if dock else shelf.load())["on"])
    if key == "widget":
        from ..widget import shelf
        desk = getattr(host, "desk", None)
        return bool((desk.state if desk else shelf.load())["on"])
    return None


def report(host):
    on = []
    for key, (name, _) in TOOLS.items():
        if key != "locker" and state(host, key):
            on.append(name)
    if (getattr(host, "settings", None) or {}).get("dictate_on"):
        on.append("Диктовка везде")
    return "Сейчас включено: " + ", ".join(on) + "." if on else "Из переключаемых инструментов сейчас ничего не включено."


def flip(host, key, on):
    """Переключить и сказать, что вышло."""
    name = TOOLS[key][0]
    if key == "locker":
        if not on:
            host.open_target("locker")
            return "Открыть запертое можно только с PIN: я открыл Locker, дальше сам."
        host.tools.screen("locker").lock_all()
        return "Запираю всё, что было открыто."
    if key != "clicker" and state(host, key) == on:
        return f"{name}: уже {'включено' if on else 'выключено'}."
    if key == "qwerty":
        from ..hotkey import service
        service.shared(host).watch_layout(on)
        return "QWERTY включён: слова не на той раскладке исправлю сам." if on else "QWERTY выключен."
    if key == "dock":
        from ..dock import service
        service.shared(host).set(on=on)
        return "Dock на экране." if on else "Dock спрятан."
    if key == "widget":
        from ..widget import desk
        table = desk.shared(host)
        if table.state["on"] != on:
            table.turn(on)
        return "Виджеты на столе." if on else "Виджеты спрятаны."
    if key == "visor":
        from ..visor import engine
        page = host.tools.screen("visor")       # капсула и кнопка возврата живут у страницы
        eye = engine.shared(host)
        if not on:
            eye.stop()
            return "Visor выключен, камера свободна."
        if page.fresh():
            host.open_target("visor")
            page.toggle()
            return "Первый раз: открыл Visor и обучение."
        page.toggle()
        if eye.on:
            return "Visor включён: камера смотрит за рукой."
        host.open_target("visor")
        return "Visor не запустился: причина в его окне."
    page = host.tools.screen("clicker")
    if not on:
        if not page.runner.on:
            return "Clicker сейчас не работает."
        page.runner.stop()
        return "Clicker остановлен."
    if page.runner.on:
        return "Clicker уже работает."
    if not page.one["steps"]:
        host.open_target("clicker")
        return "В Clicker пока нет шагов: открыл его, запиши действие."
    page.go()
    if getattr(page, "note", "") and not page.runner.on and not host.isMinimized():
        host.open_target("clicker")
        return "Clicker не стартовал: " + page.note
    return f"Запускаю сценарий «{page.one.get('name') or 'Clicker'}». Остановить: Esc или мышь в угол."


def context(host, question):
    """Состояние программы для модели — только когда вопрос этого касается."""
    said = question.lower().replace("ё", "е")
    if not re.search(r"включ|выключ|работает|запущен|активн", said) and not any(
            re.search(names, said) for _, names in TOOLS.values()):
        return ""
    return "СОСТОЯНИЕ ПРОГРАММЫ (это правда на сейчас): " + report(host)
