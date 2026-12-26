"""Черновики «Не закончено»: начал обрабатывать файл, ушёл без сохранения, и он ждёт.

Инструментам ничего знать о черновиках не нужно: их состояние читается снаружи. Черновик
появляется, когда что-то изменили, и исчезает после сохранения, сброса или через 7 дней."""
import os
import time

from PySide6.QtCore import QTimer

from . import photo, store

FILE = "drafts.json"
TTL = 7 * 24 * 3600
NAMES = {"photo": "Photo", "audio": "Аудиоредактор", "video": "Быстрая обрезка",
         "vector": "Растр в вектор"}
CLEAN = "clean"   # файл открыт, но беречь нечего: сохранён или ничего не меняли


def _photo(page):
    if not page.paths:
        return None
    real = [page.erased.get(p, p) for p in page.paths]
    path = real[page.index]
    if page.outputs or not page.dirty():
        return path, CLEAN
    frames = {page.erased.get(p, p): dict(v) for p, v in page.frames.items()}
    return path, {"paths": real, "index": page.index, "look": dict(page.look), "frames": frames}


def _audio(page):
    if not page.path or page.info is None:
        return None
    if page.outputs or page.clean():
        return page.path, CLEAN
    return page.path, {"edit": page.snapshot(), "duo": page.duo}


def _video(page):
    if not page.path or page.info is None:
        return None
    a, b = page.line.a, page.line.b
    if page.outputs or (a < .05 and b > page.line.length - .05):
        return page.path, CLEAN
    return page.path, {"a": a, "b": b}


def _vector(page):
    item = page.item()
    if not item:
        return None
    if item.get("out"):
        return item["path"], CLEAN
    return item["path"], {}


READ = {"photo": _photo, "audio": _audio, "video": _video, "vector": _vector}


def _tuples(look):
    """JSON превращает кортежи в списки: возвращаем как было."""
    blank = photo.neutral()
    return {k: tuple(v) if isinstance(blank.get(k), tuple) and isinstance(v, list) else v
            for k, v in look.items()}


class Drafts:
    def __init__(self):
        now = time.time()
        self.items = [d for d in store._read(FILE, [])
                      if now - d.get("when", 0) < TTL and d.get("tool") in READ]
        self.live = set()      # черновики, чьи файлы сейчас открыты с изменениями
        self.waiting = set()   # восстанавливаются: пока не трогать

    def save(self):
        try:
            store._write(FILE, self.items)
        except OSError:
            pass

    def find(self, key):
        return next((d for d in self.items if d["id"] == key), None)

    def drop(self, key):
        self.items = [d for d in self.items if d["id"] != key]
        self.live.discard(key)
        self.save()

    def look_at(self, pages, now=None):
        """Заглянуть в открытые инструменты и запомнить, что там не закончено."""
        now = time.time() if now is None else now
        changed = False
        for tool, page in pages.items():
            read = READ.get(tool)
            if read is None:
                continue
            found = read(page)
            if not found:
                continue
            path, state = found
            key = f"{tool}|{path}"
            if key in self.waiting:
                continue
            old = self.find(key)
            if state == CLEAN:
                if old and key in self.live:   # сохранили или вернули как было
                    self.drop(key)
                continue
            self.live.add(key)
            if old is None:
                self.items.insert(0, {"id": key, "tool": tool, "path": path, "state": state,
                                      "when": now})
                changed = True
            elif _plain(old["state"]) != _plain(state):
                old.update(state=state, when=now)
                changed = True
        if changed:
            self.items.sort(key=lambda d: -d["when"])
            del self.items[20:]
            self.save()

    def resume(self, key, open_tool):
        """«Продолжить»: открыть инструмент с тем же файлом и теми же настройками."""
        draft = self.find(key)
        if draft is None:
            return ""
        if not os.path.exists(draft["path"]):
            self.drop(key)
            return "Файла уже нет на месте, черновик убрал"
        page = open_tool(draft["tool"])
        if page is None or page.work.running:
            return "Инструмент сейчас занят"
        state, tool, path = draft["state"], draft["tool"], draft["path"]
        self.waiting.add(key)
        page.clear()
        if tool == "photo":
            paths = [p for p in state["paths"] if os.path.exists(p)]
            page.add(paths)
            page.frames.update({p: _tuples(v) for p, v in state["frames"].items() if p in paths})
            page.look.update(_tuples(state["look"]))
            page.show_at(paths.index(path), keep=False)
            page.paint_pickers()
            page.touched()
            self._done(key)
            return ""
        page.add([path])
        if tool == "vector":
            self._done(key)
            return ""

        def apply(left=100):
            if page.path != path or left <= 0:   # открыли другое или файл не прочитался
                self.waiting.discard(key)
                return
            if page.info is None:
                return QTimer.singleShot(100, page, lambda: apply(left - 1))
            if tool == "audio":
                edit = state["edit"]
                if "tape" not in edit:           # черновик прежнего «Обрезать звук»
                    from .soundlab import model
                    edit = {**model.blank(), "tape": [model.piece(path, edit["a"], edit["b"], g=edit["vol"], fi=edit["fi"], fo=edit["fo"])],
                            "even": edit["norm"], "mono": edit["mono"], "speed": edit["speed"]}
                page.resume(edit, state.get("duo", False))
            else:
                page.line.set_end("b", state["b"])
                page.line.set_end("a", state["a"])
                page.moved("both")
                page.show_times()
            self._done(key)

        apply()
        return ""

    def _done(self, key):
        self.waiting.discard(key)
        self.live.add(key)


def _plain(state):
    """Для сравнения: кортежи и списки считаются одним и тем же."""
    if isinstance(state, dict):
        return {k: _plain(v) for k, v in state.items()}
    if isinstance(state, (list, tuple)):
        return [_plain(v) for v in state]
    return state
