"""Запись экрана: FFmpeg пишет картинку кусками (пауза = новый кусок), в конце всё сводится в MP4."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque

from .. import engine
from . import sound

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Failed(Exception):
    pass


def even(value):
    return max(2, int(value) // 2 * 2)


def mac_devices(listing=None):
    """Из списка FFmpeg: ([номера экранов], [(номер, микрофон)])."""
    if listing is None:
        ran = subprocess.run([engine.ffmpeg_path(), "-hide_banner", "-f", "avfoundation",
                              "-list_devices", "true", "-i", ""], capture_output=True, timeout=20)
        listing = ran.stderr.decode("utf-8", "replace")
    screens, mics, audio = [], [], False
    for line in listing.splitlines():
        if "AVFoundation audio devices" in line:
            audio = True
        found = re.search(r"\] \[(\d+)\] (.+)$", line)
        if not found:
            continue
        index, name = int(found.group(1)), found.group(2).strip()
        if audio:
            mics.append((str(index), name))
        elif name.startswith("Capture screen"):
            screens.append(index)
    return screens, mics


def video_input(options, platform=None):
    """Часть команды FFmpeg, которая берёт картинку.

    options: rect=(x, y, w, h) в настоящих пикселях, screen=номер, fps, cursor, mic (только Mac)."""
    platform = platform or sys.platform
    x, y, wide, high = options["rect"]
    fps, cursor = str(options["fps"]), "1" if options["cursor"] else "0"
    wide, high = even(wide), even(high)
    if platform == "win32":
        return ["-f", "gdigrab", "-framerate", fps, "-draw_mouse", cursor,
                "-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{wide}x{high}",
                "-i", "desktop"], []
    if platform == "darwin":
        device = f"{options['screen']}:{options['mic'] if options.get('mic') else 'none'}"
        args = ["-f", "avfoundation", "-framerate", fps, "-capture_cursor", cursor,
                "-capture_mouse_clicks", cursor, "-pixel_format", "nv12", "-i", device]
        # x, y здесь — от угла самого экрана
        return args, [f"crop={wide}:{high}:{x}:{y}"]
    return ["-f", "x11grab", "-framerate", fps, "-draw_mouse", cursor, "-video_size",
            f"{wide}x{high}", "-i", f"{os.environ.get('DISPLAY', ':0')}+{x},{y}"], []


class Segment:
    """Один непрерывный кусок записи."""

    def __init__(self, folder, number, options):
        self.video = os.path.join(folder, f"part{number}.mkv")
        self.taps = []
        self.mac_mic = sys.platform == "darwin" and bool(options.get("mic"))
        if sys.platform == "win32":
            if options.get("system"):
                self.taps.append(sound.Tap(os.path.join(folder, f"part{number}-sys.wav"), "system"))
            if options.get("mic"):
                self.taps.append(sound.Tap(os.path.join(folder, f"part{number}-mic.wav"), "mic",
                                           options["mic"]))
        source, filters = video_input(options)
        filters = [*filters, "crop=trunc(iw/2)*2:trunc(ih/2)*2"]
        command = [engine.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
                   "-thread_queue_size", "256", *source, "-vf", ",".join(filters),
                   "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency", "-crf", "22",
                   "-pix_fmt", "yuv420p", "-r", str(options["fps"])]
        if self.mac_mic:
            command += ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
        command += ["-progress", "pipe:1", "-stats_period", "0.2", self.video]
        self.errors = deque(maxlen=12)
        self.first, self.length = None, 0.0
        try:
            self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        except OSError as problem:
            self.stop_taps()
            raise Failed("FFmpeg не запустился: " + str(problem)[:80]) from None
        self.readers = [threading.Thread(target=self.watch, daemon=True),
                        threading.Thread(target=self.collect, daemon=True)]
        for thread in self.readers:
            thread.start()

    def watch(self):
        for line in self.process.stdout:
            if line.startswith(b"out_time_us="):
                try:
                    done = int(line.split(b"=")[1]) / 1e6
                except ValueError:
                    continue
                if done > 0:
                    self.length = done
                    if self.first is None:  # когда был снят самый первый кадр
                        self.first = time.monotonic() - done

    def collect(self):
        for line in self.process.stderr:
            self.errors.append(line.decode("utf-8", "replace").strip())

    def alive(self):
        return self.process.poll() is None

    def stop_taps(self):
        for tap in self.taps:
            tap.stop()

    def stop(self):
        if self.alive():
            try:
                self.process.stdin.write(b"q")
                self.process.stdin.flush()
                self.process.stdin.close()
            except OSError:
                pass
            try:
                self.process.wait(15)
            except subprocess.TimeoutExpired:
                self.process.kill()
        for thread in self.readers:
            thread.join(2)
        self.stop_taps()
        return os.path.exists(self.video) and os.path.getsize(self.video) > 1000


def run(command):
    ran = subprocess.run(command, capture_output=True, creationflags=NO_WINDOW)
    if ran.returncode:
        lines = ran.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Failed("не получилось собрать видео: " + (lines[-1][:120] if lines else "?"))


def join_command(segment_video, taps, first, mac_mic, target):
    """Свести один кусок: картинка копируется, звук выравнивается по первому кадру."""
    command = [engine.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-i",
               segment_video]
    if mac_mic:
        return command + ["-map", "0", "-c", "copy", target]
    labels, graph = [], []
    for i, (path, started) in enumerate(taps, 1):
        lead = (first - started) if first is not None and started is not None else 0.0
        command += ["-i", path]
        if lead >= 0:  # звук начался раньше картинки: лишнее начало отрезаем
            graph.append(f"[{i}:a]atrim=start={lead:.3f},asetpts=PTS-STARTPTS[a{i}]")
        else:
            graph.append(f"[{i}:a]adelay={int(-lead * 1000)}:all=1[a{i}]")
        labels.append(f"[a{i}]")
    if not labels:
        return command + ["-map", "0:v", "-c", "copy", target]
    mix = f"amix=inputs={len(labels)}:normalize=0," if len(labels) > 1 else ""
    graph.append(f"{''.join(labels)}{mix}alimiter=limit=0.97,apad[out]")
    return command + ["-filter_complex", ";".join(graph), "-map", "0:v", "-map", "[out]",
                      "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                      "-shortest", target]


class Recording:
    def __init__(self, options):
        self.options = options
        self.folder = tempfile.mkdtemp(prefix="lovi-rec-")
        self.segments, self.current = [], None
        self.before = 0.0  # длительность прошлых кусков
        self.since = 0.0

    def start(self):
        self.current = Segment(self.folder, len(self.segments), self.options)
        self.since = time.monotonic()

    @property
    def paused(self):
        return self.current is None and bool(self.segments)

    def seconds(self):
        return self.before + (time.monotonic() - self.since if self.current else 0.0)

    def level(self):
        if not self.current:
            return 0.0
        return max((tap.level for tap in self.current.taps), default=0.0)

    def problem(self):
        """Что пошло не так прямо сейчас, или ""."""
        item = self.current
        if item and not item.alive():
            return item.errors[-1] if item.errors else "FFmpeg остановился"
        return ""

    def sound_problem(self):
        items = [*self.segments, *([self.current] if self.current else [])]
        return next((tap.problem for s in items for tap in s.taps if tap.problem), "")

    def pause(self):
        if not self.current:
            return
        segment, self.current = self.current, None
        self.before += time.monotonic() - self.since
        segment.stop()
        self.segments.append(segment)

    def resume(self):
        if self.current is None:
            self.start()

    def stop(self, target):
        """Остановить и собрать MP4 по адресу target."""
        errors = list(self.current.errors) if self.current else []
        self.pause()
        ready = []
        try:
            for i, segment in enumerate(self.segments):
                if not os.path.exists(segment.video) or os.path.getsize(segment.video) < 1000:
                    errors = errors or list(segment.errors)
                    continue
                part = os.path.join(self.folder, f"mixed{i}.mkv")
                taps = [(t.path, t.started) for t in segment.taps
                        if t.frames and os.path.exists(t.path)]
                run(join_command(segment.video, taps, segment.first, segment.mac_mic, part))
                ready.append(part)
            if not ready:
                raise Failed(" · ".join(errors[-3:])[:300] if errors else "ничего не записалось")
            listing = os.path.join(self.folder, "list.txt")
            with open(listing, "w", encoding="utf-8") as file:
                file.writelines(f"file '{os.path.basename(p)}'\n" for p in ready)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            run([engine.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
                 "-safe", "0", "-i", listing, "-c", "copy", "-movflags", "+faststart", target])
        finally:
            self.discard()
        return target

    def discard(self):
        if self.current:
            segment, self.current = self.current, None
            segment.stop()
        shutil.rmtree(self.folder, ignore_errors=True)
