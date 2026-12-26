"""Запасной показ видео: когда плеер системы кодек не тянет, кадры разбирает FFmpeg из LOVI.

Главный случай — 4K с YouTube в AV1: Qt умеет его только на видеокарте с блоком AV1 (у NVIDIA это
RTX 30 и новее), на остальных экран чёрный, причём без ошибки. Звук, перемотка и скорость остаются
за QMediaPlayer, а мост показывает кадр, который подходит к текущему месту звука."""
import os
import re
import subprocess
import tempfile
import threading
import time
from collections import deque

import numpy as np
from PySide6.QtCore import QObject, QSize, Qt, QTimer
from PySide6.QtMultimedia import QMediaPlayer, QVideoFrame, QVideoFrameFormat

from .. import engine

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WIDEST, FAST = 2560, 1920       # шире не показываем; если кадров больше 40 в секунду — ещё скромнее
AHEAD = 10                      # кадров про запас
LOST, BACK = 1.2, .25           # с: отстали или прыгнули назад настолько — начинаем с нового места
REST = .2                       # с: не чаще перезапускать, пока тянут перемотку
F = QVideoFrameFormat
SPACES = {"bt709": F.ColorSpace_BT709, "bt2020nc": F.ColorSpace_BT2020, "bt2020c": F.ColorSpace_BT2020,
          "bt470bg": F.ColorSpace_BT601, "smpte170m": F.ColorSpace_BT601}
CURVES = {"smpte2084": F.ColorTransfer_ST2084, "arib-std-b67": F.ColorTransfer_STD_B67}


def facts(text):
    """Из отчёта FFmpeg: {"codec", "wide", "high", "fps", "length", "sound", "space", "curve", "full"} или None."""
    lines = [line for line in text.splitlines() if re.search(r"Stream #\d+:\d+.*: Video: ", line)
             and "attached pic" not in line]
    if not lines:
        return None
    line = lines[0]
    size = re.search(r"\b(\d{2,5})x(\d{2,5})\b", line)
    if not size:
        return None
    wide, high = int(size[1]), int(size[2])
    aspect = re.search(r"SAR (\d+):(\d+)", line)
    if aspect and int(aspect[1]) and int(aspect[2]):
        wide = round(wide * int(aspect[1]) / int(aspect[2]))
    after = text[text.index(line) + len(line):].split("Stream #", 1)[0]
    turn = re.search(r"rotation of (-?[\d.]+)", after)
    if turn and round(abs(float(turn[1]))) % 180 == 90:     # FFmpeg повернёт сам, размеры меняются местами
        wide, high = high, wide
    rate = re.search(r"([\d.]+)(k?) fps", line) or re.search(r"([\d.]+)(k?) tbr", line)
    fps = float(rate[1]) * (1000 if rate[2] else 1) if rate else 30.0
    span = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    words = set(re.split(r"[\s,()/]+", line))
    return {"codec": re.search(r"Video: (\w+)", line)[1], "wide": wide, "high": high,
            "fps": min(120.0, max(1.0, fps)), "sound": bool(re.search(r"Stream #\d+:\d+.*: Audio: ", text)),
            "length": int(span[1]) * 3600 + int(span[2]) * 60 + float(span[3]) if span else 0.0,
            "space": next((s for s in SPACES if s in words), ""),
            "curve": next((c for c in CURVES if c in words), ""), "full": "pc" in words}


def read_facts(path):
    try:
        ran = subprocess.run([engine.ffmpeg_path(), "-hide_banner", "-nostdin", "-i", path], capture_output=True,
                             timeout=30, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError, TypeError):
        return None
    return facts(ran.stderr.decode("utf-8", "replace"))


def silence(seconds):
    """Тихий файл нужной длины: у ролика без звука плееру не по чему отсчитывать время."""
    target = os.path.join(tempfile.gettempdir(), f"lovi-silence-{round(seconds * 1000)}.flac")
    if not os.path.exists(target):
        part = f"{target}.{os.getpid()}.flac"
        subprocess.run([engine.ffmpeg_path(), "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                        "anullsrc=r=8000:cl=mono", "-t", f"{seconds:.3f}", part], check=True, timeout=60,
                       creationflags=NO_WINDOW)
        os.replace(part, target)
    return target


def fit(info, screen):
    """Размер кадра: не больше исходного и не больше, чем видно на экране. Ширина кратна 16."""
    most = FAST if info["fps"] > 40 else WIDEST
    long_side = max(info["wide"], info["high"])
    k = min(1.0, most / long_side, max(960, screen) / long_side)
    return max(16, round(info["wide"] * k / 16) * 16), max(16, round(info["high"] * k / 2) * 2)


class Feed:
    """Один запуск FFmpeg с нужного места: готовые кадры ждут в очереди."""

    def __init__(self, path, info, size, at, hurry):
        self.info, self.size, self.at, self.hurry = info, size, at, hurry
        self.deep = bool(info["curve"])         # HDR несём в 10 битах, тон сводит вывод Qt
        self.frames, self.room = deque(), threading.Semaphore(AHEAD)
        self.stopped, self.ended, self.count, self.begun = False, False, 0, time.monotonic()
        wide, high = size
        command = [engine.ffmpeg_path(), "-v", "error", "-nostdin"]
        if hurry:       # процессор не успевает: второстепенные кадры не разбираем
            command += ["-skip_frame", "noref", "-skip_loop_filter", "all"]
        command += ["-ss", f"{max(0.0, at):.3f}", "-i", path, "-map", "0:v:0", "-an", "-sn", "-dn",
                    "-vf", f"fps={info['fps']:g},scale={wide}:{high}:flags=fast_bilinear,"
                           f"format={'p010le' if self.deep else 'nv12'}", "-f", "rawvideo", "-"]
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        stdin=subprocess.DEVNULL, bufsize=0, creationflags=NO_WINDOW)
        threading.Thread(target=self.read, daemon=True).start()

    def look(self):
        shape = F(QSize(*self.size), F.Format_P010 if self.deep else F.Format_NV12)
        shape.setColorSpace(SPACES.get(self.info["space"], F.ColorSpace_BT709 if self.size[1] >= 720
                                       else F.ColorSpace_BT601))
        shape.setColorTransfer(CURVES.get(self.info["curve"], F.ColorTransfer_BT709))
        shape.setColorRange(F.ColorRange_Full if self.info["full"] else F.ColorRange_Video)
        return shape

    def read(self):
        wide, high = self.size
        line, shape = wide * (2 if self.deep else 1), self.look()
        raw = bytearray(line * high * 3 // 2)
        view = memoryview(raw)
        try:
            while not self.stopped:
                got = 0
                while got < len(raw):
                    more = self.process.stdout.readinto(view[got:])
                    if not more:
                        return
                    got += more
                frame = QVideoFrame(shape)
                if not frame.map(QVideoFrame.WriteOnly):
                    return
                start = 0
                for plane, rows in ((0, high), (1, high // 2)):
                    step, size = frame.bytesPerLine(plane), line * rows
                    if step == line:
                        frame.bits(plane)[:size] = view[start:start + size]
                    else:
                        into = np.frombuffer(frame.bits(plane), np.uint8)[:step * rows].reshape(rows, step)
                        into[:, :line] = np.frombuffer(raw, np.uint8, size, start).reshape(rows, line)
                        del into
                    start += size
                frame.unmap()
                while not self.room.acquire(timeout=.2):
                    if self.stopped:
                        return
                self.frames.append((self.at + self.count / self.info["fps"], frame))
                self.count += 1
        except (OSError, ValueError):
            pass
        finally:
            self.ended = True
            self.process.stdout.close()
            self.process.wait()

    def take(self):
        item = self.frames.popleft()
        self.room.release()
        return item

    def stop(self):
        self.stopped = True
        try:
            self.process.kill()
        except OSError:
            pass


class Bridge(QObject):
    """Показывает в sink кадры path в такт плееру player."""

    def __init__(self, player, parent=None):
        super().__init__(parent)
        self.player = player
        self.path = self.info = self.sink = self.feed = self.last = None
        self.shown, self.slow, self.hurry, self.screen = -1.0, 0, False, 1280
        self.spot, self.stamp = 0.0, 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    @property
    def on(self):
        return self.path is not None

    def start(self, path, info, sink, screen):
        self.stop()
        self.path, self.info, self.sink, self.screen = path, info, sink, screen
        self.slow, self.hurry = 0, False
        self.spot, self.stamp = self.player.position() / 1000, time.monotonic()
        self.begin(self.spot)
        self.timer.start(max(4, round(500 / info["fps"])))

    def stop(self):
        self.timer.stop()
        if self.feed:
            self.feed.stop()
        self.path = self.info = self.sink = self.feed = self.last = None

    def aim(self, sink, screen):
        """Другой экран (холст, мини-окно) или другой размер окна."""
        if sink is not self.sink:
            self.sink = sink
            if self.last is not None:
                sink.setVideoFrame(self.last)
        self.screen = screen
        if self.feed and fit(self.info, screen)[0] > self.feed.size[0] * 1.2:
            self.begin(self.now())

    def begin(self, at):
        if self.feed:
            self.feed.stop()
        length = self.info["length"]
        if length:
            at = min(at, max(0.0, length - .1))
        self.shown = -1.0
        self.feed = Feed(self.path, self.info, fit(self.info, self.screen), at, self.hurry)

    def now(self):
        """Место звука. Плеер сообщает его ступеньками, между ними досчитываем сами."""
        said, clock = self.player.position() / 1000, time.monotonic()
        guess = self.spot
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            guess += (clock - self.stamp) * self.player.playbackRate()
            self.spot = said if abs(said - guess) > .06 else guess + (said - guess) * .1
        else:
            self.spot = said
        self.stamp = clock
        return self.spot

    def tick(self):
        feed, at = self.feed, self.now()
        fresh = None
        # первый кадр нового места показываем сразу: при перемотке картинка не должна ждать
        while feed.frames and (feed.frames[0][0] <= at + .5 / self.info["fps"] or self.shown < 0 and fresh is None):
            fresh = feed.take()
        if fresh:
            self.shown, self.last = fresh
            self.sink.setVideoFrame(self.last)
        if time.monotonic() - feed.begun < REST:
            return
        edge = self.shown if self.shown >= 0 else feed.at
        if at < edge - BACK - 1 / self.info["fps"]:
            self.begin(at)
        elif at > edge + LOST and not (feed.ended and not feed.frames and feed.count and at < edge + 2 * LOST):
            if feed.ended and self.info["length"] and edge > self.info["length"] - LOST - .5:
                return      # картинка кончилась чуть раньше звука
            behind = feed.count and at - edge < LOST + 1.0      # отстал сам, а не из-за перемотки
            self.slow += bool(behind)
            self.hurry = self.hurry or self.slow >= 2
            self.begin(at + (.5 if behind else 0.0))
