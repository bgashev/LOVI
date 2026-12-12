"""Запись на компьютер того, что шлёт телефон: кадры сразу жмёт FFmpeg, звук копится рядом,
в конце они склеиваются в один файл. Кадры и звук приходят из потоков сети."""
import os
import queue
import subprocess
import tempfile
import threading
import time

from .. import engine

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LAG = .25  # на столько секунд звук может отстать, прежде чем добавим тишину


def filters(mirror, turn, wide, high):
    """Тот же поворот и отражение, что на экране; размер держим по первому кадру."""
    steps = ["hflip"] if mirror else []
    steps += {90: ["transpose=1"], 180: ["hflip", "vflip"], 270: ["transpose=2"]}.get(turn, [])
    wide, high = wide - wide % 2, high - high % 2
    steps += [f"scale={wide}:{high}:force_original_aspect_ratio=decrease",
              f"pad={wide}:{high}:(ow-iw)/2:(oh-ih)/2", "format=yuv420p"]
    return ",".join(steps)


class Recorder:
    """video=False — пишем только звук. size — размер первого кадра уже после поворота."""

    def __init__(self, path, video=True, size=(1280, 720), mirror=False, turn=0):
        self.path, self.video = path, video
        self.begun = time.monotonic()
        self.origin = None if video else self.begun  # звук отсчитываем от первого кадра
        self.rate, self.written, self.problem = 0, 0, ""
        self.lock = threading.Lock()
        self.work = tempfile.TemporaryDirectory(prefix="lovi-cam-")
        self.sound = os.path.join(self.work.name, "sound.pcm")
        self.picture = os.path.join(self.work.name, "picture.mp4")
        self.audio = open(self.sound, "wb")
        self.process, self.closed = None, False
        if video:
            self.frames = queue.Queue(maxsize=30)
            self.process = subprocess.Popen(
                [engine.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
                 "-use_wallclock_as_timestamps", "1", "-f", "mjpeg", "-i", "pipe:0",
                 "-vf", filters(mirror, turn, *size), "-r", "30", "-c:v", "libx264",
                 "-preset", "veryfast", "-crf", "20", self.picture],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW)
            self.writer = threading.Thread(target=self.pump, daemon=True)
            self.writer.start()

    def seconds(self):
        return time.monotonic() - self.begun

    def pump(self):
        while True:
            data = self.frames.get()
            if data is None:
                break
            try:
                self.process.stdin.write(data)
            except (OSError, ValueError):
                self.problem = "кодировщик остановился"
                break

    def feed_video(self, data):
        if self.closed or not self.video:
            return
        with self.lock:
            if self.origin is None:
                self.origin = time.monotonic()
        try:
            self.frames.put_nowait(data)
        except queue.Full:
            pass  # компьютер не успевает — теряем кадр, но не копим задержку

    def feed_audio(self, pcm, rate):
        with self.lock:
            if self.closed or self.origin is None or (self.rate and rate != self.rate):
                return
            self.rate = rate
            self.pad(len(pcm))
            self.audio.write(pcm)
            self.written += len(pcm)

    def pad(self, coming=0):
        """Телефон молчал (выключен микрофон, пропала связь) — заполняем тишиной."""
        gap = int((time.monotonic() - self.origin) * self.rate) * 2 - self.written - coming
        if gap > LAG * self.rate * 2:
            self.audio.write(bytes(gap))
            self.written += gap

    def stop(self):
        """Дописывает файл и возвращает путь; пустая строка — сохранять было нечего."""
        with self.lock:
            if self.closed:
                return ""
            self.closed = True
            if self.rate:
                self.pad()
            self.audio.close()
        try:
            if self.video:
                self.frames.put(None)
                self.writer.join(timeout=10)
                try:
                    self.process.stdin.close()
                except OSError:
                    pass
                self.process.wait(timeout=60)
                if not os.path.exists(self.picture) or not os.path.getsize(self.picture):
                    return ""
            elif not self.written:
                return ""
            command = [engine.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y"]
            if self.video:
                command += ["-i", self.picture]
            if self.written:
                command += ["-f", "s16le", "-ar", str(self.rate), "-ac", "1", "-i", self.sound,
                            "-c:a", "aac", "-b:a", "192k"]
            if self.video:
                command += ["-c:v", "copy"]
            done = subprocess.run(command + [self.path], capture_output=True,
                                  creationflags=NO_WINDOW)
            return self.path if done.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            if self.process:
                self.process.kill()
            return ""
        finally:
            try:
                self.work.cleanup()
            except OSError:
                pass
