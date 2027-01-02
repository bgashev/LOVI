"""Узлы сценария: что умеет каждый, какие у него настройки и как он выполняется.

Шаг хранится словарём {"do": ключ, …настройки}. run(ctx, args) работает в потоке сценария; всё, что трогает окна
Qt и буфер обмена, идёт через ctx.gui. Текст и файлы текут по цепочке: ctx.text и ctx.files."""
import fnmatch
import json
import os
import re
import shutil
import time
from datetime import datetime
from urllib.parse import quote_plus

from .. import store
from . import formats, system, textwork, undo
from .system import Trouble

GROUPS = (("text", "Текст"), ("look", "Оформление текста"), ("sign", "Знаки и вставки"), ("list", "Достать и посчитать"), ("ai", "Текст с LOVI AI"), ("window", "Окна"), ("sound", "Звук и экран"), ("power", "Система"), ("file", "Файлы и папки"),
          ("run", "Программы и сайты"), ("flow", "Ход сценария"), ("lovi", "Инструменты LOVI"))
NOT_ON_MAC = ("explorer", "pin")      # на Mac такого не бывает вовсе: в списке действий их нет

SPOTS = (("left", "Левая половина"), ("right", "Правая половина"), ("wide", "Две трети слева"), ("third1", "Левая треть"), ("third2", "Средняя треть"),
         ("third3", "Правая треть"), ("q1", "Верх слева"), ("q2", "Верх справа"), ("q3", "Низ слева"), ("q4", "Низ справа"), ("center", "По центру"), ("full", "Весь экран"))


class Step:
    def __init__(self, key, group, icon, title, about, run, fields=(), windows=False):
        self.key, self.group, self.icon, self.title, self.about = key, group, icon, title, about
        self.run, self.fields, self.windows = run, fields, windows

    def start(self):
        """Шаг с начальными настройками."""
        return {"do": self.key, **{name: usual for name, _, _, usual, *_ in self.fields}}

    def note(self, args):
        """Подпись узла: главная настройка словами."""
        for name, _, kind, usual, *rest in self.fields:
            value = args.get(name, usual)
            if kind == "choice":
                return dict(rest[0]).get(value, self.about)
            if kind == "apps":
                return ", ".join(str(v)[:1].upper() + str(v)[1:] for v in value) if value else "программы не выбраны"
            if kind == "layout":
                return f"{len(value)} окон на местах" if value else "окна не запомнены"
            if value not in ("", None, False, []):
                line = str(value).splitlines()[0]
                return os.path.basename(line.rstrip("/\\")) or line if kind in ("folder", "file", "app") else line + (" с" if kind == "seconds" else " %" if kind == "percent" else "")
        return self.about


def fill(text, ctx):
    """{дата}, {имя}, {ответ}… → значения."""
    now = datetime.now()
    first = ctx.files[0] if ctx.files else ""
    values = {"дата": now.strftime("%d.%m.%Y"), "дата-файл": now.strftime("%Y-%m-%d"), "время": now.strftime("%H:%M"), "год": now.strftime("%Y"),
              "месяц": now.strftime("%m"), "день": now.strftime("%d"), "ответ": ctx.answer, "текст": ctx.text, "файл": first,
              "имя": os.path.splitext(os.path.basename(first))[0], "папка": os.path.dirname(first)}
    if "{буфер}" in text:
        values["буфер"] = ctx.clipboard()
    return re.sub(r"\{([а-яё-]+)\}", lambda m: str(values.get(m[1], m[0])), text)


def safe(name):
    """Имя без знаков, которых не терпит Windows."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name).strip(" .") or "без имени"


def free(path):
    """Занятое имя не перезаписываем: рядом встанет «(2)»."""
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = f"{stem} ({n}){ext}"
        n += 1
    return path


def folder_of(args, ctx, name="folder"):
    path = os.path.expanduser(fill(args.get(name) or "", ctx))
    if not path:
        raise Trouble("в этом шаге не выбрана папка")
    return path


def need_files(ctx):
    if not ctx.files:
        raise Trouble("до этого шага не дошёл ни один файл")
    return ctx.files


def app_windows(ctx, args):
    if not args.get("app"):
        return [w for w in system.windows() if w[0] == ctx.window] or system.windows()[:1]
    found = system.matching(args["app"])
    if not found:
        raise Trouble(f"окно «{Step_name(args['app'])}» не открыто")
    return found


def Step_name(app):
    return os.path.splitext(os.path.basename(app))[0]


# --- текст ---
def take(ctx, args):
    ctx.text = ctx.selection()


def accent(ctx, args):
    word = ctx.selection()
    what, made = textwork.accent(word)
    if what == "no":
        raise Trouble(made)
    if what == "add":                       # букву не перепечатываем: её шрифт и цвет остаются
        system.press("right")
        ctx.type(textwork.ACCENT)
    else:
        ctx.type(made)


def change(ctx, args):
    made = textwork.TOOLS[args.get("how", "layout")][2](ctx.selection())
    if not made:
        raise Trouble("в выделенном нет того, что нужно изменить")
    ctx.replace(made)


def wrap(ctx, args):
    before, after = (fill(args.get(k, ""), ctx) for k in ("before", "after"))
    if not before and not after:
        raise Trouble("не задано, что добавить")
    text = ctx.selection()
    if after and not before and not text.endswith(after):   # только «после»: выделенное не трогаем, его оформление цело
        system.press("right")
        return ctx.type(after)
    ctx.replace(textwork.wrap(text, before, after))


def swap(ctx, args):
    try:
        ctx.replace(textwork.swap(ctx.selection(), args.get("find", ""), fill(args.get("to", ""), ctx), args.get("rule", False)))
    except ValueError as problem:
        raise Trouble(str(problem)) from None


def dig(ctx, args):
    name, find = textwork.DIG[args.get("what", "phones")]
    ctx.text = find(ctx.text or ctx.selection())
    if not ctx.text:
        raise Trouble(f"не нашёл: {name.lower()}")
    ctx.copy(ctx.text)
    lines = ctx.text.splitlines()
    ctx.say(f"В буфере: {lines[0]}" + (f" и ещё {len(lines) - 1}" if len(lines) > 1 else ""))


def percent(ctx, args):
    ctx.replace(textwork.percent(ctx.selection(), float(args.get("share", 10))))


def collect(ctx, args):
    """Копилка: выделенное добавляется к тому, что уже в буфере."""
    piece, was = ctx.selection(), ctx.clipboard()
    mine = ctx.shared.get("pile") == was and was
    ctx.shared["pile"] = f"{was}\n{piece}" if mine else piece
    ctx.copy(ctx.shared["pile"])
    ctx.say(f"В копилке: {len(ctx.shared['pile'].splitlines())}")


def invent(ctx, args):
    size = int(args.get("size", 300))
    ctx.paste({"fish": lambda: textwork.fish(size), "password": lambda: textwork.password(max(8, min(64, size))),
               "date": lambda: fill("{дата}", ctx), "stamp": lambda: fill("{дата} {время}", ctx)}[args.get("what", "fish")]())


def calculate(ctx, args):
    text = ctx.selection()
    made = textwork.count(text)
    if made is None:
        raise Trouble("выдели пример, например 1200*3+15%")
    ctx.text = made
    ctx.replace(f"{text.rstrip().rstrip('=').rstrip()} = {made}" if args.get("keep", True) else made)


def think(ctx, args):
    if not ctx.text:
        ctx.text = ctx.selection()
    ctx.text = ctx.lovi_ai(args.get("how", "fix"), ctx.text)
    if args.get("back", True):
        ctx.replace(ctx.text)


def put_back(ctx, args):
    ctx.replace(ctx.text)


def type_text(ctx, args):
    text = fill(args.get("text", ""), ctx)
    ctx.paste(text) if len(text) > 60 or "\n" in text else ctx.type(text)


def copy(ctx, args):
    ctx.copy(fill(args.get("text") or "{текст}", ctx))


def from_clipboard(ctx, args):
    ctx.text = ctx.clipboard()
    if not ctx.text:
        raise Trouble("в буфере обмена нет текста")


# --- окна ---
def app_name(app):
    return Step_name(app) if app else ""


def before_windows(ctx):
    """Запомнить, как стояли окна, до первого шага, который их двигает."""
    if system.WINDOWS and not any(a["op"] == "windows" for a in ctx.acts):
        ctx.undo("windows", saved=system.layout())


def place(ctx, args):
    if system.MAC:
        ctx.lost.append("место окна")
        return system.place_mac(args.get("spot", "left"), ctx.gui(screens_of), int(args.get("screen", 1)) - 1, app_name(args.get("app")))
    before_windows(ctx)
    system.place(app_windows(ctx, args)[0][0], args.get("spot", "left"), int(args.get("screen", 1)) - 1)


def screens_of():
    from PySide6.QtGui import QGuiApplication
    return sorted(s.availableGeometry().getRect() for s in QGuiApplication.screens())


def layout(ctx, args):
    if not args.get("saved"):
        raise Trouble("открой шаг и нажми «Запомнить окна»")
    before_windows(ctx)
    system.restore_layout(args["saved"])


def hide_all(ctx, args):
    if system.MAC:
        ctx.kept["apps"] = system.hide_apps()
        return ctx.undo("shown", names=ctx.kept["apps"])
    before_windows(ctx)
    ctx.kept["layout"] = system.layout()
    for window, *_ in system.windows():
        system.user.ShowWindow(window, 7)


def show_all(ctx, args):
    if ctx.kept.get("apps"):
        system.show_apps(ctx.kept.pop("apps"))
    if ctx.kept.get("layout"):
        system.restore_layout(ctx.kept.pop("layout"))


def show_app(ctx, args):
    if system.MAC:
        return system.launch(args["app"], app=True) if args.get("app") else None
    system.focus(app_windows(ctx, args)[0][0])


def close_apps(ctx, args):
    ctx.lost.append("закрытые окна")
    if system.MAC:
        if not args.get("app"):
            raise Trouble("на Mac выбери, какую программу закрыть")
        return system.quit_app(app_name(args["app"]))
    if args.get("app"):
        for window, *_ in app_windows(ctx, args):
            system.close(window)
        return
    for window, _, name in system.windows():
        if name not in system.SACRED and "lovi" not in name and window != ctx.window:
            system.close(window)


def shut_apps(ctx, args):
    """Несколько программ сразу и до конца. Ту, что запустила сценарий, не трогаем."""
    names = [n for n in args.get("apps") or [] if n]
    if not names:
        raise Trouble("не выбрано, какие программы закрыть")
    own, roads = starter(ctx), system.roads()
    made = system.shut([n for n in names if system.program(n) != own], bool(args.get("hard")), ctx.sleep)
    stay = [name[:1].upper() + name[1:] for name, gone in made if not gone]
    gone = {name: roads[name] for name, shut in made if shut and roads.get(name)}
    ctx.asleep.update(gone)
    if gone:
        ctx.undo("closed", roads=list(gone.values()))
        if any(s["do"] == "reopen" for s in ctx.plan["steps"]):
            sleeping({**sleeping(), ctx.plan["id"]: {"app": own, "roads": list(ctx.asleep.values())}})
    if stay:
        ctx.say("Осталось открытым: " + ", ".join(stay[:3]) + ("" if args.get("hard") else ". Спрашивает о сохранении"))


def starter(ctx):
    """Программа, с которой всё началось: «Если открылась …»."""
    return system.program((ctx.plan.get("when") or {}).get("app") or "")


def sleeping(fresh=None):
    """Кого разбудить: лежит на диске, чтобы перезапуск LOVI посреди игры ничего не потерял."""
    path = store.data_dir() / "hotkey_asleep.json"
    if fresh is None:
        try:
            kept = json.loads(path.read_text("utf-8"))
            return kept if isinstance(kept, dict) else {}
        except (OSError, ValueError):
            return {}
    path.write_text(json.dumps(fresh, ensure_ascii=False), "utf-8")


def forget(name):
    kept = sleeping()
    if kept.pop(name, None) is not None:
        sleeping(kept)


def until_closed(app, sleep):
    """Ждать, сколько бы ни шла игра. Запускалки любят закрыться и открыться другой программой: верим, когда тихо несколько секунд."""
    calm = 0
    while calm < 3:
        calm = 0 if app in system.processes() else calm + 1
        sleep(2.0)


def reopen(ctx, args):
    """Разбудить тех, кого закрыл этот же сценарий."""
    if not ctx.asleep:
        return
    woken = []
    for name, road in ctx.asleep.items():
        if name not in system.processes() and system.wake(road):
            woken.append(name[:1].upper() + name[1:])
        ctx.sleep(.6)                               # по одной: иначе все разом тормозят компьютер
    ctx.asleep = {}
    ctx.acts = [a for a in ctx.acts if a["op"] != "closed"]
    forget(ctx.plan["id"])
    if woken:
        ctx.say("Снова открыл: " + ", ".join(woken[:4]))


def resume(sleep):
    """LOVI перезапустили, пока шла игра: дождаться и всё-таки разбудить."""
    for name, one in sleeping().items():
        if one.get("app"):
            until_closed(one["app"], sleep)
        now = system.processes()
        for road in one.get("roads") or []:
            if system.program(road) not in now and os.path.exists(road):
                system.wake(road)
                sleep(.6)
        forget(name)


def pin(ctx, args):
    window = app_windows(ctx, args)[0][0]
    on = system.pin(window)
    ctx.undo("pin", window=int(window))
    ctx.say("Окно поверх всех" if on else "Окно откреплено")


def turn(op, now, act):
    """Настройка системы: запомнить прежнее, поменять."""
    def run(ctx, args):
        try:
            was = now()
        except Exception:                       # прежнее не узнали: сам шаг важнее
            was = None
        act(ctx, args)
        ctx.undo(op, was=was) if was is not None else ctx.lost.append(undo.NAMES[op])
    return run


def volume(ctx, args):
    system.set_volume(args.get("level", 40))


def mute(ctx, args):
    mode, mic = {"on": True, "off": False}.get(args.get("mode")), args.get("what") == "mic"
    was = system.muted(mic)
    off = system.set_mute(mode, mic)
    ctx.undo("mute", was=was, mic=mic)
    if args.get("what") == "mic":
        ctx.say("Микрофон выключен" if off else "Микрофон включён")


# --- файлы ---
def newest(ctx, args):
    home, masks = folder_of(args, ctx), [m.strip() for m in (args.get("mask") or "*").split(",")]
    try:
        found = [e.path for e in os.scandir(home) if e.is_file() and any(fnmatch.fnmatch(e.name.lower(), m.lower()) for m in masks)]
    except OSError:
        raise Trouble("папка не открылась") from None
    if not found:
        raise Trouble(f"в папке нет файлов {', '.join(masks)}")
    ctx.files = sorted(found, key=os.path.getmtime, reverse=True)[:max(1, int(args.get("count", 1)))]


def picked(ctx, args):
    ctx.files = ctx.picked_files()


def make_folders(ctx, args):
    home, made = folder_of(args, ctx), []
    for line in (args.get("tree") or "").splitlines():
        line = fill(line.strip(), ctx)
        if line:
            path = os.path.join(home, *(safe(part) for part in re.split(r"[\\/]", line)))
            ctx.folder_made(path)
            made.append(path)
    if not made:
        raise Trouble("не задано, какие папки создать")
    ctx.kept["made"] = made[0]


def carry(ctx, args):
    home, out = args.get("folder") and folder_of(args, ctx) or ctx.kept.get("made"), []
    if not home:
        raise Trouble("не выбрано, куда класть файлы")
    ctx.folder_made(home)
    sources = [fill(args["source"], ctx)] if args.get("source") else need_files(ctx)
    for path in sources:
        if not os.path.exists(path):
            raise Trouble(f"нет файла {os.path.basename(path)}")
        to = free(os.path.join(home, os.path.basename(path)))
        if args.get("how") == "move":
            out.append(shutil.move(path, to))
            ctx.undo("move", now=out[-1], was=os.path.abspath(path))
        else:
            out.append(shutil.copy2(path, to))
            ctx.undo("made", now=out[-1], mark=undo.mark(out[-1]))
    ctx.files = out


def rename(ctx, args):
    out = []
    for n, path in enumerate(need_files(ctx), 1):
        ctx.files = [path]
        name = safe(fill(args.get("name") or "{имя}", ctx).replace("{номер}", f"{n:02d}"))
        to = free(os.path.join(os.path.dirname(path), name + os.path.splitext(path)[1]))
        os.rename(path, to)
        ctx.undo("move", now=os.path.abspath(to), was=os.path.abspath(path))
        out.append(to)
    ctx.files = out


KINDS = {"Картинки": "jpg jpeg png webp gif heic bmp tif tiff svg", "Видео": "mp4 mov mkv avi webm m4v", "Звук": "mp3 wav flac m4a ogg aac",
         "Документы": "pdf doc docx xls xlsx ppt pptx txt rtf csv", "Макеты": "cdr ai psd eps indd fig", "Архивы": "zip rar 7z tar gz", "Программы": "exe msi dmg pkg"}


def sort_folder(ctx, args):
    home, moved = folder_of(args, ctx), 0
    for entry in list(os.scandir(home)):
        ext = os.path.splitext(entry.name)[1].lower().lstrip(".")
        kind = next((k for k, exts in KINDS.items() if ext in exts.split()), None)
        if entry.is_file() and kind and time.time() - entry.stat().st_mtime > 60:      # свежее может ещё качаться
            ctx.folder_made(os.path.join(home, kind))
            to = shutil.move(entry.path, free(os.path.join(home, kind, entry.name)))
            ctx.undo("move", now=os.path.abspath(to), was=os.path.abspath(entry.path))
            moved += 1
    ctx.say(f"Разложил файлов: {moved}")


def trash(ctx, args):
    for path in need_files(ctx):
        now = system.to_bin(path)
        ctx.undo("move", now=now, was=os.path.abspath(path)) if now else ctx.lost.append("файл из корзины")
    ctx.files = []


def reveal(ctx, args):
    if args.get("folder"):
        return system.launch(folder_of(args, ctx))
    if ctx.files:
        return system.reveal(ctx.files[0])
    if ctx.kept.get("made"):
        return system.launch(ctx.kept["made"])
    raise Trouble("показывать нечего: нет ни файла, ни папки")


# --- программы ---
def open_app(ctx, args):
    if not args.get("app"):
        raise Trouble("не выбрана программа")
    if args.get("once", True) and system.WINDOWS:
        found = system.matching(Step_name(args["app"]))
        if found and not args.get("with_file"):
            return system.focus(found[0][0])
    if system.MAC:
        return system.launch(args["app"], ctx.files[0] if args.get("with_file") and ctx.files else "", app=True)
    system.launch(args["app"], f'"{ctx.files[0]}"' if args.get("with_file") and ctx.files else "")


def site(ctx, args):
    for line in (args.get("url") or "").splitlines():
        line = line.strip()
        if line:
            for name in ("{текст}", "{ответ}", "{буфер}"):
                if name in line:
                    line = line.replace(name, quote_plus(fill(name, ctx)))
            system.launch(line if re.match(r"[a-z][a-z0-9+.-]*:", line, re.I) else "https://" + line)
            time.sleep(.15)


def command(ctx, args):
    """Команда в консоли, которой не видно. Текст и файлы сценария команда берёт из LOVI_TEXT и LOVI_FILE: в саму строку
    их не вставляем, иначе скопированный кем-то текст мог бы стать командой."""
    line = args.get("line", "").strip()
    if not line:
        raise Trouble("команда пустая")
    folder = os.path.expanduser(args.get("folder", "").strip()) or os.path.expanduser("~")
    if not os.path.isdir(folder):
        raise Trouble("папки для команды нет")
    if args.get("admin"):                       # только то, что человек разрешил заранее
        from . import admin
        return admin.run(ctx.plan["id"], args, args.get("how") != "leave")
    extra = {"LOVI_TEXT": ctx.text or "", "LOVI_FILE": (ctx.files or [""])[0], "LOVI_FILES": "\n".join(map(str, ctx.files or []))}
    if args.get("how") == "leave":              # сценарий идёт дальше, команда живёт сама
        return system.console(line, args.get("shell", "powershell"), folder, extra)
    code, out, bad = system.console(line, args.get("shell", "powershell"), folder, extra, 60 * max(1.0, float(args.get("limit") or 10)))
    ctx.text = out or ctx.text
    if code:
        why = next((row.strip() for row in (bad or out).splitlines() if row.strip()), "")
        raise Trouble("команда закончилась ошибкой" + (f": {why[:120]}" if why else f" (код {code})"))


# --- ход ---
def wait(ctx, args):
    ctx.sleep(float(args.get("seconds", 1)))


def is_open(app):
    if system.WINDOWS:
        return bool(system.matching(app))
    name = Step_name(app).lower()
    return bool(name) and any(name in p for p in system.processes())


def wait_app(ctx, args):
    if args.get("what") == "close":                 # пустая программа — та, что запустила сценарий; ждём без срока
        app = system.program(args.get("app") or "") or starter(ctx)
        if not app:
            raise Trouble("не выбрано, закрытия какой программы ждать")
        ctx.rest("Жду, когда закроется " + app[:1].upper() + app[1:])
        return until_closed(app, ctx.sleep)
    end = time.monotonic() + float(args.get("limit", 30))
    while time.monotonic() < end:
        if is_open(args.get("app", "")) == (args.get("what", "open") == "open"):
            return
        ctx.sleep(.3)
    raise Trouble("не дождался программу")


def ask(ctx, args):
    ctx.answer = ctx.ask(fill(args.get("question") or "Как назвать?", ctx))


def only_if(ctx, args):
    what, value = args.get("what", "link"), args.get("value", "")
    checks = {"link": lambda: bool(re.match(r"https?://\S+$", (ctx.text or ctx.clipboard()).strip())), "text": lambda: bool(ctx.text),
              "file": lambda: bool(ctx.files), "app": lambda: is_open(value),
              "word": lambda: value.lower() in (ctx.text or ctx.clipboard()).lower(), "work": lambda: 9 <= datetime.now().hour < 18}
    if not checks[what]():
        ctx.finish("Условие не выполнено, дальше не иду")


def sweep(ctx, args):
    ctx.say(f"Освободил {system.sweep_temp() / 1048576:.0f} МБ")
    ctx.lost.append("временные файлы")
    if args.get("bin"):
        system.empty_bin()
        ctx.lost.append("корзину")


def take_back(ctx, args):
    ctx.say(ctx.service.take_back(ctx))


def second(ctx, args):
    ctx.second_press()


def keys(ctx, args):
    system.hands_off()
    for combo in (args.get("combo") or "").splitlines():
        if combo.strip():
            system.press(combo)
            ctx.sleep(.06)


def after_lovi(ctx, args):
    ctx.wait_lovi()


def confirm(ctx, args):
    if not ctx.confirm(fill(args.get("question") or "Продолжить?", ctx)):
        ctx.finish("Остановлено")


# --- LOVI ---
def lovi(key, args=None):
    """Действие LOVI AI как узел: файлы цепочки на входе, готовые на выходе."""
    def run(ctx, own):
        ctx.files = ctx.skill(key, {**(args or {}), **{k: v for k, v in own.items() if k != "do"}})
    return run


def download(ctx, args):
    link = re.search(r"https?://\S+", ctx.text or ctx.clipboard())
    if not link:
        raise Trouble("в буфере обмена нет ссылки")
    ctx.files = ctx.skill("download", {"url": link[0], "what": args.get("what", "video")})


APP, SPOT = ("app", "Программа", "app", ""), ("spot", "Куда", "choice", "left", SPOTS)
ONOFF = (("switch", "Переключить"), ("on", "Включить"), ("off", "Выключить"))
STEPS = {s.key: s for s in (
    Step("accent", "text", "accent", "Поставить ударение", "на выделенную букву", accent),
    Step("look", "look", "bold", "Оформить", "жирный, зачеркнуть, маркер", formats.run, (("how", "Как", "choice", "bold", formats.KINDS),)),
    Step("change", "text", "swap", "Изменить на месте", "раскладка, регистр, списки", change,
         (("how", "Что сделать", "choice", "layout", tuple((k, v[1]) for k, v in textwork.TOOLS.items())),)),
    Step("swap", "text", "again", "Найти и заменить", "в выделенном", swap, (("find", "Найти", "text", ""), ("to", "Заменить на", "text", ""), ("rule", "Это правило (regex)", "toggle", False))),
    Step("take", "text", "text", "Взять выделенное", "в любой программе", take),
    Step("back", "text", "paste", "Вставить обратно", "вместо выделенного", put_back),
    Step("plain", "text", "paste", "Вставить без оформления", "чистый текст из буфера", lambda c, a: c.paste(c.clipboard())),
    Step("collect", "text", "plus", "В копилку", "собрать куски по одному", collect),
    Step("copy", "text", "copy", "Скопировать", "в буфер обмена", copy, (("text", "Что скопировать", "text", "{текст}"),)),
    Step("clip", "text", "clip", "Взять из буфера", "скопированный текст", from_clipboard),
    Step("accent", "sign", "accent", "Поставить ударение", "на выделенную букву", accent),
    Step("wrap", "sign", "quote", "Добавить к выделенному", "знак до или после", wrap, (("before", "До", "text", ""), ("after", "После", "text", "°"))),
    Step("type", "sign", "key", "Напечатать", "заготовку, реквизиты", type_text, (("text", "Текст", "lines", ""),)),
    Step("invent", "sign", "ai", "Придумать и вставить", "рыба, пароль, дата", invent,
         (("what", "Что", "choice", "fish", (("fish", "Текст-рыба"), ("password", "Пароль"), ("date", "Дата"), ("stamp", "Дата и время"))), ("size", "Сколько знаков", "number", 300))),
    Step("dig", "list", "down", "Достать из текста", "телефоны, почты, ссылки", dig, (("what", "Что", "choice", "phones", tuple((k, v[0]) for k, v in textwork.DIG.items())),)),
    Step("count", "list", "count", "Посчитать пример", "прямо в тексте", calculate, (("keep", "Оставить сам пример", "toggle", True),)),
    Step("percent", "list", "count", "Цены на процент", "выше или ниже", percent, (("share", "Процент, можно с минусом", "number", 10),)),
    Step("measure", "list", "text", "Сколько тут знаков", "слова и время чтения", lambda c, a: c.say(textwork.measure(c.selection()))),
    Step("ai", "ai", "ai", "LOVI AI с текстом", "исправить, перевести", think,
         (("how", "Что сделать", "choice", "fix", (("fix", "Исправить ошибки"), ("brief", "Сделать короче"), ("expand", "Раскрыть подробнее"), ("formal", "Деловым тоном"), ("warm", "Теплее и проще"),
                                                 ("reply", "Составить ответ"), ("headline", "Придумать заголовок"), ("tags", "Подобрать хэштеги"),
                                                 ("to:ru", "На русский"), ("to:kk", "На казахский"), ("to:en", "На английский"))), ("back", "Сразу вставить на место", "toggle", True))),
    Step("place", "window", "wins", "Поставить окно", "половина, треть, четверть", place, (SPOT, APP, ("screen", "Монитор", "number", 1))),
    Step("layout", "window", "grid", "Вернуть раскладку", "все окна по местам", layout, (("saved", "Окна", "layout", []),), True),
    Step("hide", "window", "eye", "Спрятать все окна", "одним разом", hide_all),
    Step("show", "window", "wins", "Вернуть окна", "как стояли", show_all),
    Step("focus", "window", "app", "Показать окно", "поверх остальных", show_app, (APP,)),
    Step("pin", "window", "pin", "Закрепить поверх", "и открепить", pin, (APP,), True),
    Step("close", "window", "x", "Закрыть", "с вопросом о сохранении", close_apps, (APP,)),
    Step("icons", "window", "grid", "Значки стола", "спрятать, показать", turn("icons", lambda: system.icons_seen(), lambda c, a: system.icons({"on": True, "off": False}.get(a.get("mode")))), (("mode", "Значки", "choice", "switch", ONOFF),)),
    Step("volume", "sound", "vol", "Громкость", "ровно столько", turn("volume", lambda: system.get_volume(), volume), (("level", "Громкость", "percent", 40),)),
    Step("mute", "sound", "mic", "Звук или микрофон", "выключить, включить", mute,
         (("what", "Что", "choice", "mic", (("mic", "Микрофон"), ("sound", "Звук"))), ("mode", "Как", "choice", "switch", (("switch", "Переключить"), ("on", "Выключить"), ("off", "Включить"))))),
    Step("media", "sound", "play", "Музыка", "пауза, дальше", lambda c, a: system.media(a.get("what", "play")),
         (("what", "Кнопка", "choice", "play", (("play", "Играть и пауза"), ("next", "Следующая"), ("prev", "Прошлая"))),)),
    Step("theme", "sound", "moon", "Тема системы", "тёмная, светлая", turn("theme", lambda: system.theme_now(), lambda c, a: system.theme(a.get("kind", "switch"))),
         (("kind", "Тема", "choice", "switch", (("switch", "Переключить"), ("dark", "Тёмная"), ("light", "Светлая"))),)),
    Step("bright", "sound", "sun", "Яркость", "экран ноутбука", turn("bright", lambda: system.bright_now(), lambda c, a: system.brightness(a.get("level", 60))), (("level", "Яркость", "percent", 60),), True),
    Step("notices", "sound", "bell", "Уведомления", "тишина и обратно", turn("notices", lambda: system.registry(system.NOTES, "ToastEnabled") in (None, 1), lambda c, a: system.notices({"on": True, "off": False}.get(a.get("mode")))), (("mode", "Уведомления", "choice", "off", ONOFF),), True),
    Step("projector", "sound", "app", "Мониторы", "расширить, повторить", lambda c, a: system.projector(a.get("mode", "extend")),
         (("mode", "Режим", "choice", "extend", (("extend", "Расширить"), ("clone", "Повторить"), ("internal", "Только основной"), ("external", "Только второй"))),), True),
    Step("wallpaper", "sound", "image", "Обои", "сменить картинку", turn("wallpaper", lambda: system.wallpaper_now(), lambda c, a: system.wallpaper(a.get("file") or (c.files or [""])[0])), (("file", "Картинка", "file", ""),)),
    Step("lock", "power", "lock", "Заблокировать", "экран входа", lambda c, a: system.lock()),
    Step("dark", "power", "eye", "Погасить экран", "компьютер работает", lambda c, a: system.screen_off()),
    Step("sleep", "power", "moon", "Сон и выключение", "спать, перезагрузка", lambda c, a: c.power(a.get("act", "sleep")),
         (("act", "Что", "choice", "sleep", (("sleep", "Усыпить"), ("off", "Выключить"), ("restart", "Перезагрузить"))),)),
    Step("plan", "power", "bolt", "Режим питания", "тише или мощнее", turn("plan", lambda: system.power_now(), lambda c, a: system.power(a.get("plan", "max"))),
         (("plan", "Режим", "choice", "max", (("save", "Экономия"), ("normal", "Обычный"), ("max", "Мощность"))),), True),
    Step("kill", "power", "x", "Снять зависшее", "без вопросов", lambda c, a: system.kill(a.get("app") or (app_windows(c, a) or [("", "", "")])[0][2]), (APP,)),
    Step("shut", "power", "x", "Закрыть программы", "и фоновые тоже, до конца", shut_apps, (("apps", "Какие закрыть", "apps", []), ("hard", "Не ждать сохранения", "toggle", False))),
    Step("reopen", "power", "again", "Вернуть закрытые", "те, что закрыл сценарий", reopen),
    Step("sweep", "power", "broom", "Убрать мусор", "временные файлы", sweep,
         (("bin", "И очистить корзину", "toggle", False),)),
    Step("explorer", "power", "again", "Оживить панель задач", "перезапуск Проводника", lambda c, a: system.restart_explorer(), windows=True),
    Step("picked", "file", "file", "Выделенные файлы", "в Проводнике", picked),
    Step("newest", "file", "clock", "Свежий файл", "из папки", newest, (("folder", "Папка", "folder", "~/Downloads"), ("mask", "Какие", "text", "*.pdf"), ("count", "Сколько", "number", 1))),
    Step("folders", "file", "dir", "Создать папки", "по шаблону", make_folders, (("tree", "Папки, по строке", "lines", "{ответ}\n{ответ}/Макет\n{ответ}/Печать"), ("folder", "Где", "folder", "~/Desktop"))),
    Step("carry", "file", "copy", "Переложить файлы", "копия или перенос", carry,
         (("how", "Как", "choice", "copy", (("copy", "Скопировать"), ("move", "Перенести"))), ("folder", "Куда", "folder", ""), ("source", "Свой файл", "file", ""))),
    Step("rename", "file", "save", "Переименовать", "по шаблону", rename, (("name", "Имя", "text", "{имя} {дата-файл}"),)),
    Step("sort", "file", "grid", "Разложить папку", "по видам файлов", sort_folder, (("folder", "Папка", "folder", "~/Downloads"),)),
    Step("trash", "file", "bin", "В корзину", "можно вернуть", trash),
    Step("reveal", "file", "dir", "Открыть папку", "файл выделен", reveal, (("folder", "Папка", "folder", ""),)),
    Step("app", "run", "app", "Запустить", "программу или игру", open_app, (APP, ("with_file", "Открыть в ней файл сценария", "toggle", False))),
    Step("site", "run", "globe", "Открыть сайты", "сразу несколько", site, (("url", "Адреса, по строке", "lines", ""),)),
    Step("command", "run", "code", "Команда", "консоль, без окна", command,
         (("line", "Команда", "lines", ""), ("shell", "Чем выполнить", "choice", "powershell", (("powershell", "PowerShell"), ("cmd", "CMD"))),
          ("how", "Сценарий", "choice", "wait", (("wait", "Ждёт её конца"), ("leave", "Идёт дальше"))),
          ("limit", "Ждать не больше, минут", "number", 10), ("folder", "В какой папке", "folder", ""),
          ("admin", "От имени администратора", "toggle", False))),
    Step("keys", "flow", "key", "Нажать клавиши", "за тебя", keys, (("combo", "Сочетания, по строке", "lines", "ctrl+s"),)),
    Step("wait", "flow", "clock", "Подождать", "пауза между делами", wait, (("seconds", "Секунд", "seconds", 1),)),
    Step("waitapp", "flow", "clock", "Дождаться запуска", "откроется, закроется", wait_app, (("what", "Когда", "choice", "open", (("open", "Откроется"), ("close", "Закроется"))), APP)),
    Step("afterlovi", "flow", "clock", "Дождаться LOVI", "пока всё доделает", after_lovi),
    Step("ask", "flow", "ask", "Спросить", "имя, число, текст", ask, (("question", "Вопрос", "text", "Как назвать?"),)),
    Step("confirm", "flow", "ask", "Переспросить", "да или нет", confirm, (("question", "Вопрос", "text", "Продолжить?"),)),
    Step("if", "flow", "fork", "Только если", "иначе стоп", only_if,
         (("what", "Условие", "choice", "link", (("link", "В буфере ссылка"), ("text", "Есть текст"), ("file", "Есть файл"), ("app", "Открыта программа или игра"), ("word", "В тексте есть слово"), ("work", "Рабочее время"))), ("value", "Слово или программа", "text", ""))),
    Step("second", "flow", "again", "Ждать второго нажатия", "первое сделает, второе вернёт", second),
    Step("undo", "flow", "undo", "Откатить", "последний сценарий", take_back),
    Step("say", "flow", "bell", "Показать сообщение", "в углу экрана", lambda c, a: c.say(fill(a.get("text") or "Готово", c)), (("text", "Текст", "text", "Готово"),)),
    Step("download", "lovi", "down", "Скачать по ссылке", "видео или звук", download, (("what", "Что", "choice", "video", (("video", "Видео"), ("audio", "Звук"), ("photos", "Фото"))),)),
    Step("minus", "lovi", "mic", "Убрать голос", "минус или вокал", lovi("remove_voice"), (("keep", "Оставить", "choice", "minus", (("minus", "Музыку"), ("voice", "Голос"), ("both", "Обе дорожки"))),)),
    Step("press", "lovi", "press", "Сжать", "меньше вес", lovi("compress")),
    Step("convert", "lovi", "swap", "Сменить формат", "картинка, видео, звук", lovi("convert"), (("format", "Формат", "choice", "JPG", tuple((f, f) for f in ("JPG", "PNG", "WEBP", "PDF", "MP4", "GIF", "MP3", "WAV"))),)),
    Step("bg", "lovi", "image", "Убрать фон", "у картинки", lovi("remove_background")),
    Step("up", "lovi", "image", "Увеличить фото", "нейросетью", lovi("upscale")),
    Step("scan", "lovi", "file", "Сделать скан", "из фото листа", lovi("scan_document")),
    Step("glue", "lovi", "file", "Склеить PDF", "в один файл", lovi("pdf_join")),
    Step("pack", "lovi", "dir", "Упаковать в архив", "ZIP", lovi("pack")),
    Step("transcribe", "lovi", "text", "Расшифровать речь", "в документ", lovi("transcribe")),
    Step("phone", "lovi", "phone", "На телефон", "Drop", lovi("to_phone")))}


LINKS = {"if": "Если", "waitapp": "Когда", "second": "Когда"}


def link(steps, n):
    """Связка перед плашкой: 0 — «Если» случилось, 1 — «То» сделать, дальше «Потом». Условия и ожидания начинают новую пару."""
    if n == 0:
        return "Если"
    return LINKS.get(steps[n - 1]["do"]) or ("То" if n == 1 or steps[n - 2]["do"] in LINKS else "Потом")


def check(steps):
    """Прочитать шаги из файла: незнакомое выбросить, недостающее дописать."""
    made = []
    for one in steps if isinstance(steps, list) else ():
        if isinstance(one, dict) and one.get("do") in STEPS:
            start = STEPS[one["do"]].start()
            sid = {"sid": one["sid"][:12]} if isinstance(one.get("sid"), str) else {}       # постоянное имя шага, когда сценарий общий для компьютеров
            at = one.get("at")                                                              # где плашку положили на полотне
            spot = {"at": [int(v) for v in at]} if isinstance(at, list) and len(at) == 2 and all(isinstance(v, (int, float)) and abs(v) < 1e5 for v in at) else {}
            made.append({**sid, **spot, **{k: one.get(k, v) if isinstance(one.get(k, v), type(v)) or isinstance(v, (int, float)) and isinstance(one.get(k), (int, float)) else v for k, v in start.items()}})
    return made[:20]
