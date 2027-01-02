"""Анимированный клип для экспорта: FFmpeg читает кадры, Qt рисует движение, FFmpeg пишет.

Рисует тот же anim.draw, что и предпросмотр: расходиться им негде."""
import subprocess
import tempfile
from dataclasses import replace

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .. import convert, pdfmaker
from ..convert import Failed
from . import anim, fx, matte
from .model import BACKS, place


def _exactly(stream, count):
    data = bytearray()
    while len(data) < count:
        piece = stream.read(count - len(data))
        if not piece:
            return None
        data += piece
    return bytes(data)


def reading(project, clip):
    """Какого размера читать кадры клипа: с ключами — под самый крупный масштаб, но не больше двух холстов."""
    wide, high = project.size
    if clip.keys:
        clip = replace(clip, scale=max(key[3] for key in clip.keys), keys=[])
    w, h, _, _ = place(clip, wide, high)
    if clip.keys or w > 2 * wide or h > 2 * high:
        k = min(1.0, 2 * wide / w, 2 * high / h)
        w, h = max(2, round(w * k / 2) * 2), max(2, round(h * k / 2) * 2)
    return w, h


def render(project, clip, length, source, writer, progress=lambda *_: None,
           cancelled=lambda: False, background=True, under=None, deep=False):
    """source: команда, отдающая кадры клипа bgra в stdout; writer: команда, берущая кадры
    всего холста bgra из stdin. deep: то же самое в 16 битах на канал (rgba64le)."""
    size, plain, mixed = (8, QImage.Format_RGBA64, QImage.Format_RGBA64_Premultiplied) if deep else (4, QImage.Format_ARGB32, QImage.Format_ARGB32_Premultiplied)
    if under and not background:
        under = None
    wide, high = project.size
    w, h = reading(project, clip)
    canvas_box = QRectF(0, 0, wide, high)
    total = round(length * project.fps)
    errors = tempfile.TemporaryFile()
    hidden = dict(creationflags=convert.NO_WINDOW, stderr=errors)
    reader = subprocess.Popen(source, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, **hidden)
    encoder = subprocess.Popen(writer, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, **hidden)
    canvas = QImage(wide, high, mixed)
    data, ground = None, QImage(under) if under else QImage()
    try:
        for number in range(total):
            if cancelled():
                raise pdfmaker.Cancelled()
            fresh = _exactly(reader.stdout, w * h * size)
            data = fresh or data  # файл кончился на кадр раньше: держим последний
            if data is None:
                raise Failed("не прочитать кадры: " + clip.name)
            frame = matte.apply(QImage(data, w, h, w * size, plain), clip)   # хромакей и маска
            canvas.fill(QColor(BACKS[project.back]) if background else Qt.transparent)
            t = clip.start + number / project.fps
            came, stays = anim.progress(clip, t)
            now = clip.posed(t)
            bw, bh, left, top = place(now, wide, high)
            box = QRectF(left, top, bw, bh)
            painter = QPainter(canvas)
            passed = anim.joined(clip, t)
            if not ground.isNull() and passed < 1:
                painter.drawImage(canvas_box, ground)          # прошлый клип ещё виден под новым
            painter.setOpacity(now.opacity)
            anim.enter(painter, canvas_box, box, frame, clip, came, stays, passed if not ground.isNull() else 1.0, t,
                       before=ground if not ground.isNull() else None)
            painter.end()
            # прозрачный холст отдаём с обычной (не умноженной) прозрачностью
            out = canvas if background else canvas.convertToFormat(plain)
            encoder.stdin.write(bytes(out.constBits()))
            if number % 5 == 0:
                progress((number + 1) / total)
        encoder.stdin.close()
        if encoder.wait(600):
            errors.seek(0)
            raise Failed("не записать кадры: " + errors.read()[-200:].decode("utf-8", "replace"))
        progress(1.0)
    except (BrokenPipeError, OSError, subprocess.TimeoutExpired):
        errors.seek(0)
        raise Failed("кодирование оборвалось: "
                     + errors.read()[-200:].decode("utf-8", "replace")) from None
    finally:
        for process in (reader, encoder):
            if process.poll() is None:
                process.kill()
            process.wait()
        if not fx.main():                       # поток сохранения кончился: видеокарту вернуть
            fx.done()
        reader.stdout.close()
        if not encoder.stdin.closed:
            try:
                encoder.stdin.close()
            except OSError:
                pass
        errors.close()
