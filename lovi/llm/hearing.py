"""Модель речи в отдельном процессе.

Пока нейросеть открывается, Python держит общий замок, и окно стоит: на полугигабайте модели речи
это секунды, причём сразу после запуска программы. Здесь её открывает и слушает другой процесс,
а окно только передаёт звук и забирает текст. Процесс не поднялся — слушаем по-старому, у себя."""
import atexit
import os
import struct
import subprocess
import sys
import threading

import numpy as np

from . import hear
from .. import journal

HEAD = struct.Struct("<Bi")         # вид ответа, длина
READY, TEXT, TROUBLE = range(3)
live = set()


def command(folder):
    from .. import roles
    return roles.command("speech", "--listen", str(folder))


class Gone(Exception):
    """Процесс закончился раньше времени."""


class Far:
    """Вызывается так же, как hear.Recognizer: звук → текст."""

    def __init__(self, folder):
        self.folder, self.turn, self.process = str(folder), threading.Lock(), None
        self.wake()

    def wake(self):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        self.process = subprocess.Popen(command(self.folder), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, creationflags=flags)
        live.add(self.process)
        try:
            kind, said = self.answer()
        except Gone:
            self.close()
            raise
        if kind != READY:
            self.close()
            raise hear.Failed(said)
        from .engine import lift
        lift(self.process)          # модель на месте: слушать надо уже с обычной скоростью

    def answer(self):
        head = self.process.stdout.read(HEAD.size)
        if len(head) < HEAD.size:
            raise Gone()
        kind, size = HEAD.unpack(head)
        return kind, self.process.stdout.read(size).decode("utf-8", "replace")

    def ask(self, sound):
        try:
            self.process.stdin.write(struct.pack("<i", len(sound)) + sound)
            self.process.stdin.flush()
        except (OSError, ValueError):
            raise Gone() from None
        return self.answer()

    def __call__(self, audio):
        sound = np.asarray(audio, np.float32).tobytes()
        with self.turn:
            try:
                kind, said = self.ask(sound)
            except Gone:            # процесс сняли или он упал: поднимаем ещё раз
                self.close()
                self.wake()
                kind, said = self.ask(sound)
        if kind == TROUBLE:
            raise hear.Failed(said)
        return said

    def close(self):
        process = self.process
        if process is None:
            return
        live.discard(process)
        if process.poll() is None:
            process.kill()
        for pipe in (process.stdin, process.stdout):
            try:
                pipe.close()
            except OSError:
                pass

    def __del__(self):
        try:
            self.close()
        except Exception:
            journal.note()


def opened(folder):
    """Готовая к работе модель речи: в своём процессе, а если он не поднялся — здесь."""
    try:
        return Far(folder)
    except (OSError, Gone):
        return hear.Recognizer(folder)


@atexit.register
def drop():
    for process in list(live):
        if process.poll() is None:
            process.kill()


# --- со стороны дочернего процесса ---------------------------------------------------
def serve(folder) -> int:
    source, target = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr         # чужая печать не должна попасть в ответы

    def tell(kind, said=""):
        data = said.encode("utf-8")
        target.write(HEAD.pack(kind, len(data)) + data)
        target.flush()

    try:
        try:
            model = hear.Recognizer(folder)
        except Exception as problem:
            tell(TROUBLE, str(problem) or "модель распознавания не открылась")
            return 1
        tell(READY)
        while True:
            head = source.read(4)
            if len(head) < 4:
                return 0            # окно закрылось
            sound = source.read(struct.unpack("<i", head)[0])
            try:
                tell(TEXT, model(np.frombuffer(sound, np.float32)))
            except Exception as problem:
                tell(TROUBLE, str(problem) or "Распознавание не получилось")
    except OSError:
        return 0
