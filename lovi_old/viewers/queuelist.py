"""Очередь плеера без Qt: порядок, перестановка, перемешивание и список .m3u8."""
import os
import random


class Queue:
    def __init__(self):
        self.items, self.at = [], 0

    @property
    def current(self):
        return self.items[self.at] if 0 <= self.at < len(self.items) else None

    def set(self, items, current=None):
        self.items = list(dict.fromkeys(items))
        self.at = self.items.index(current) if current in self.items else 0

    def add(self, paths):
        self.items += [p for p in dict.fromkeys(paths) if p not in self.items]

    def select(self, path):
        """False, если такого файла в очереди нет."""
        if path not in self.items:
            return False
        self.at = self.items.index(path)
        return True

    def step(self, direction, wrap=True):
        if not self.items:
            return None
        to = self.at + direction
        if not wrap and not 0 <= to < len(self.items):
            return None
        self.at = to % len(self.items)
        return self.current

    def move(self, a, b):
        if not (0 <= a < len(self.items) and 0 <= b < len(self.items)):
            return
        playing = self.current
        self.items.insert(b, self.items.pop(a))
        self.at = self.items.index(playing)

    def remove(self, i):
        """Играющий не убираем."""
        if 0 <= i < len(self.items) and i != self.at:
            del self.items[i]
            self.at -= i < self.at

    def shuffle(self):
        """Играющий становится первым, остальные вперемешку."""
        if len(self.items) < 2:
            return
        playing = self.current
        rest = [p for p in self.items if p != playing]
        random.shuffle(rest)
        self.items, self.at = [playing, *rest], 0

    def save(self, target):
        folder = os.path.dirname(os.path.abspath(target))
        lines = ["#EXTM3U"]
        for path in self.items:
            near = os.path.dirname(os.path.abspath(path)).startswith(folder)
            lines.append(os.path.relpath(path, folder) if near else path)
        with open(target, "w", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")


def load(path):
    """Файлы из .m3u / .m3u8, которые действительно есть на диске."""
    with open(path, "rb") as file:
        raw = file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1251", "replace")
    folder = os.path.dirname(os.path.abspath(path))
    found = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            full = os.path.normpath(os.path.join(folder, line))
            if os.path.isfile(full):
                found.append(full)
    return found
