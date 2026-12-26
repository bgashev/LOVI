"""Откат сценария: каждый шаг, который что-то меняет, записывает, как это вернуть.

Записи — простые словари, поэтому живут на диске и переживают перезапуск: «Генеральную уборку» можно вернуть и
завтра. Возвращаем с конца. Ничего не затираем: занятое имя получает «(2)», изменённую с тех пор копию не трогаем."""
import json
import os
import shutil
import time
import uuid

from .. import store
from . import system
from .system import Trouble

RUNS, DAYS, FRESH = 10, 7, 90           # сколько сценариев помним, сколько дней, сколько секунд верим Ctrl+Z
SESSION = uuid.uuid4().hex[:8]          # номера окон живут до перезапуска
NAMES = {"move": "файлы", "made": "новые файлы", "folder": "папки", "windows": "окна", "shown": "окна", "pin": "окно", "volume": "громкость", "mute": "звук", "theme": "тему",
         "bright": "яркость", "notices": "уведомления", "icons": "значки стола", "wallpaper": "обои", "plan": "режим питания", "closed": "программы", "text": "текст"}


def path():
    return store.data_dir() / "hotkey_undo.json"


def mark(name):
    """По чему узнаём, что файл с тех пор не меняли."""
    at = os.stat(name)
    return [at.st_size, int(at.st_mtime)]


def free(name):
    stem, ext = os.path.splitext(name)
    n = 2
    while os.path.exists(name):
        name = f"{stem} ({n}){ext}"
        n += 1
    return name


# --- как вернуть одну запись: True — вернули, False — нечего или нельзя ---
def move(one, _):
    now, was = one["now"], one["was"]
    if not os.path.exists(now):
        return False
    os.makedirs(os.path.dirname(was), exist_ok=True)
    shutil.move(now, free(was))
    note = os.path.join(os.path.dirname(now), "$I" + os.path.basename(now)[2:])
    if os.path.basename(now).startswith("$R") and os.path.isfile(note):    # бирка корзины Windows больше не нужна
        os.remove(note)
    return True


def made(one, _):
    if not os.path.isfile(one["now"]) or mark(one["now"]) != one["mark"]:
        return False
    system.to_bin(one["now"])
    return True


def folder(one, _):
    try:
        os.rmdir(one["now"])                # только пустую
        return True
    except OSError:
        return False


def windows(one, _):
    return bool(system.restore_layout(one["saved"]))


def shown(one, _):
    system.show_apps(one["names"])
    return True


def pin(one, _):
    if one["session"] != SESSION:
        return False
    system.pin(one["window"])
    return True


def text(one, host):
    """Чужая программа отменяет вставку сама, если человек ещё там и прошло мало времени."""
    if one["session"] != SESSION or time.time() - one["at"] > FRESH or system.front_mark() != one["window"]:
        return False
    system.hands_off()
    for _ in range(one["times"]):
        system.press("ctrl+z")
        time.sleep(.05)
    return True


def closed(one, _):
    return any([system.wake(road) for road in one["roads"] if os.path.exists(road)])


def simple(act):
    return lambda one, _: (act(one), True)[1]


BACK = {"move": move, "made": made, "folder": folder, "windows": windows, "shown": shown, "pin": pin, "text": text, "closed": closed,
        "volume": simple(lambda o: system.set_volume(o["was"])), "mute": simple(lambda o: system.set_mute(o["was"], o.get("mic", False))),
        "theme": simple(lambda o: system.theme(o["was"])), "bright": simple(lambda o: system.brightness(o["was"])),
        "notices": simple(lambda o: system.notices(o["was"])), "icons": simple(lambda o: system.icons(o["was"])),
        "wallpaper": simple(lambda o: system.wallpaper(o["was"])), "plan": simple(lambda o: system.power_id(o["was"]))}


class Journal:
    def __init__(self):
        try:
            saved = json.loads(path().read_text("utf-8"))
            self.runs = [r for r in saved if isinstance(r, dict) and r.get("acts") and time.time() - r.get("at", 0) < DAYS * 86400][-RUNS:]
        except (OSError, ValueError, TypeError):
            self.runs = []

    def keep(self):
        try:
            spare = path().with_suffix(".new")
            spare.write_text(json.dumps(self.runs, ensure_ascii=False), "utf-8")
            os.replace(spare, path())
        except (OSError, TypeError):
            pass

    def add(self, name, acts, lost=()):
        if acts:
            self.runs = [*self.runs, {"name": name, "at": time.time(), "acts": acts, "lost": sorted(set(lost))}][-RUNS:]
            self.keep()

    def last(self):
        return self.runs[-1] if self.runs else None

    def back(self):
        """Вернуть последний сценарий. Возвращает строку для человека."""
        run = self.last()
        if run is None:
            raise Trouble("возвращать нечего: сценарии ещё ничего не меняли")
        self.runs.pop()
        self.keep()                         # второе нажатие не должно повторить то же самое
        done, failed = {}, {}
        for one in reversed(run["acts"]):
            what = NAMES.get(one.get("op"), "")
            try:
                good = BACK[one["op"]](one, None)
            except (OSError, KeyError, TypeError, AttributeError, shutil.Error, Trouble):
                good = False
            (done if good else failed)[what] = (done if good else failed).get(what, 0) + 1
        count = lambda found: ", ".join(f"{k}: {n}" if k in ("файлы", "новые файлы", "папки") else k for k, n in found.items() if k)
        if not done:
            raise Trouble(f"«{run['name']}» уже не вернуть: всё изменилось с тех пор")
        line = f"«{run['name']}»: вернул {count(done)}"
        if failed or run["lost"]:
            line += ". Не вернуть: " + ", ".join(x for x in (count(failed), *run["lost"]) if x)
        return line
