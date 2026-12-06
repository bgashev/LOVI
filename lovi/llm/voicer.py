"""Голос для «Созвона»: один дочерний процесс держит модель и озвучивает фразу за фразой."""
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from ..toolwork import Failed
from . import media


class Voicer:
    def __init__(self, folder, sid=0, speed=1.0, popen=subprocess.Popen):
        self.folder, self.sid, self.speed, self.popen = str(folder), sid, speed, popen
        self.temp = tempfile.mkdtemp(prefix="lovi-call-")
        self.process = None
        self.count = 0
        self.lock = threading.Lock()

    def start(self):
        job = os.path.join(self.temp, "job.json")
        with open(job, "w", encoding="utf-8") as file:
            json.dump({"folder": self.folder, "serve": True}, file)
        flags = 0x08000000 if os.name == "nt" else 0
        root = str(Path(__file__).resolve().parents[2])
        self.process = self.popen(
            media.child_command(job), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, creationflags=flags,
            cwd=None if media.frozen() else root,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    def say(self, text, stale=None):
        """Фраза → путь к WAV. Зовётся из фонового потока.
        stale: если к очереди на голос фраза уже не нужна (нажали другой голос) — пропускаем."""
        with self.lock:
            if stale and stale():
                return ""
            if not self.process or self.process.poll() is not None:
                self.start()
            self.count += 1
            output = os.path.join(self.temp, f"{self.count}.wav")
            line = json.dumps({"text": text, "output": output, "sid": self.sid, "speed": self.speed})
            try:
                self.process.stdin.write((line + "\n").encode("utf-8"))
                self.process.stdin.flush()
                while True:
                    answer = self.process.stdout.readline().decode("utf-8", "replace").strip()
                    if answer == "ok":
                        return output
                    if answer.startswith("!") or not answer and self.process.poll() is not None:
                        raise Failed(answer[1:] or "голос остановился")
            except OSError as error:
                raise Failed("голос остановился") from error

    def warm(self):
        """Открыть модель заранее, чтобы первое нажатие на голос не ждало загрузки."""
        try:
            self.say("Да.")
        except Exception:
            pass

    def close(self):
        process, self.process = self.process, None
        if process and process.poll() is None:
            process.kill()
