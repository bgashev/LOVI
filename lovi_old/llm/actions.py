"""Команды чата, у которых нет своей плашки: простой монтаж, листы PDF картинками,
надпись на PDF, вектор из макета CorelDRAW. Каждая: run(files, args, say, cancelled, ctx)."""
import os
import subprocess
import tempfile

from .. import convert, toolwork

# --- простой монтаж ---------------------------------------------------------
VIDEO_OPS = ("join", "rotate", "vertical", "square", "mute")
_ENCODE = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]


def _size(info):
    """Ширина и высота кадра из отчёта FFmpeg (с учётом того, что их надо чётными)."""
    import re
    found = re.search(r"\b(\d{2,5})x(\d{2,5})\b", info["video"][0]) if info["video"] else None
    if not found:
        raise toolwork.Failed("в этом файле нет картинки, только звук")
    return int(found[1]) // 2 * 2, int(found[2]) // 2 * 2


def _shown_size(path):
    """Размер кадра так, как его видно: телефонный поворот уже применён."""
    frame = toolwork.frame_at(path, 0, 100000)
    if frame[:4] == b"\x89PNG":
        wide, high = int.from_bytes(frame[16:20], "big"), int.from_bytes(frame[20:24], "big")
        return wide // 2 * 2, high // 2 * 2
    return _size(toolwork.media_info(path))


def _render(command, length, target, say, cancelled, caption):
    part = toolwork.draft(os.path.dirname(target), "mp4")
    try:
        convert.run_ffmpeg([*command, "-progress", "pipe:1", part], length,
                           lambda v: say(v, caption), cancelled)
        if not os.path.getsize(part):
            raise toolwork.Failed("получился пустой файл")
        os.replace(part, target)
        return target
    finally:
        if os.path.exists(part):
            os.remove(part)


def _join(files, say, cancelled, ctx):
    if len(files) < 2:
        raise toolwork.Failed("для склейки нужно хотя бы два видео")
    infos = [toolwork.media_info(path) for path in files]
    wide, high = _shown_size(files[0])
    command = [convert.tool(), "-y", "-v", "error", "-nostdin"]
    for path in files:
        command += ["-i", path]
    graph, pads = [], ""
    for n, info in enumerate(infos):
        graph.append(f"[{n}:v:0]scale={wide}:{high}:force_original_aspect_ratio=decrease,"
                     f"pad={wide}:{high}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{n}]")
        if info["audio"]:
            graph.append(f"[{n}:a:0]aresample=48000,aformat=channel_layouts=stereo[a{n}]")
        else:  # у куска нет звука — подставляем тишину той же длины
            graph.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{info['duration']:.3f}[a{n}]")
        pads += f"[v{n}][a{n}]"
    graph.append(f"{pads}concat=n={len(files)}:v=1:a=1[v][a]")
    command += ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", *_ENCODE]
    target = convert.free_path(ctx["folder"], toolwork._stem(files[0]) + " — вместе", "mp4")
    return [_render(command, sum(i["duration"] for i in infos), target, say, cancelled, "Склеиваю")]


def video_edit(files, args, say, cancelled, ctx):
    op = args.get("op")
    if op not in VIDEO_OPS:
        raise toolwork.Failed("что сделать с видео: склеить, повернуть, сделать вертикальным, "
                              "квадратным или убрать звук?")
    if op == "join":
        return _join(files, say, cancelled, ctx)
    made = []
    for number, path in enumerate(files):
        info = toolwork.media_info(path)
        if not info["video"]:
            raise toolwork.Failed("это не видео")
        head = [convert.tool(), "-y", "-v", "error", "-nostdin", "-i", path,
                "-map", "0:v:0", "-map", "0:a:0?"]
        if op == "mute":
            tail, label = ["-an", "-c:v", "copy", "-movflags", "+faststart"], "без звука"
        elif op == "rotate":
            turn = round(float(args.get("degrees") or 90) / 90) % 4
            if not turn:
                raise toolwork.Failed("на сколько повернуть: 90, 180 или 270?")
            flip = {1: "transpose=1", 2: "hflip,vflip", 3: "transpose=2"}[turn]
            tail, label = ["-vf", flip, *_ENCODE], "повёрнут"
        else:  # 9:16 и 1:1: кадр целиком по центру на размытом фоне из него же
            wide, high = (1080, 1920) if op == "vertical" else (1080, 1080)
            graph = (f"split[a][b];[a]scale={wide}:{high}:force_original_aspect_ratio=increase,"
                     f"crop={wide}:{high},boxblur=28:2[back];[b]scale={wide}:{high}:"
                     f"force_original_aspect_ratio=decrease[front];"
                     f"[back][front]overlay=(W-w)/2:(H-h)/2,setsar=1")
            tail, label = ["-vf", graph, *_ENCODE], "9×16" if op == "vertical" else "квадрат"
        target = convert.free_path(ctx["folder"], f"{toolwork._stem(path)} — {label}", "mp4")
        made.append(_render([*head, *tail], info["duration"], target,
                            lambda v, c, n=number: say((n + v) / len(files), c), cancelled,
                            "Обрабатываю видео"))
    return made


# --- PDF --------------------------------------------------------------------
MOST_PAGES = 200


def pdf_pictures(path, fmt, folder, say, cancelled):
    """Каждый лист PDF отдельной картинкой, 150 точек на дюйм."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtPdf import QPdfDocument
    document = QPdfDocument(None)
    try:
        if document.load(path) != QPdfDocument.Error.None_:
            raise toolwork.Failed("не открывается этот PDF (пароль или файл повреждён)")
        total = document.pageCount()
        if total > MOST_PAGES:
            raise toolwork.Failed(f"в PDF {total} листов, за раз переделаю до {MOST_PAGES}")
        ext, stem, made = fmt.lower(), toolwork._stem(path), []
        for n in range(total):
            if cancelled():
                raise toolwork.Cancelled()
            say(n / total, f"Лист {n + 1} из {total}")
            points = document.pagePointSize(n)
            scale = min(150 / 72, 6000 / max(points.width(), points.height(), 1))
            size = QSize(round(points.width() * scale), round(points.height() * scale))
            shot = document.render(n, size)
            sheet = QImage(size, QImage.Format_RGB32)
            sheet.fill(QColor("white"))
            painter = QPainter(sheet)
            painter.drawImage(0, 0, shot)
            painter.end()
            label = f"{stem} — лист {n + 1}" if total > 1 else stem
            target = convert.free_path(folder, label, ext)
            if not sheet.save(target, "JPG" if ext == "jpg" else ext.upper(), 92):
                raise toolwork.Failed("не смог сохранить картинку")
            made.append(target)
        return made
    finally:
        document.close()


CORNERS = ("bottom-right", "bottom-left", "top-right", "top-left", "bottom", "top", "center")


def pdf_stamp(files, args, say, cancelled, ctx):
    """Надпись или подпись текстом поверх листа."""
    import pikepdf

    from ..viewers import pdf as viewer
    text = str(args.get("text") or "").strip()
    picture = ""
    if args.get("image"):
        picture = next(iter(ctx.get("images") or []), "")
        if not picture:
            raise toolwork.Failed("приложи картинку с подписью вместе с PDF")
    if not text and not picture:
        raise toolwork.Failed("что написать на странице?")
    corner = args.get("corner") if args.get("corner") in CORNERS else "bottom-right"
    colour = str(args.get("color") or "#1d1b18")
    points = max(6.0, min(96.0, float(args.get("size") or 16)))
    made = []
    for number, path in enumerate(files):
        edits = viewer.Edits(path)
        try:
            total = len(edits.marks)
            which = str(args.get("pages") or "last")
            if which == "all":
                chosen = list(range(total))
            elif which in ("first", "last"):
                chosen = [0 if which == "first" else total - 1]
            else:
                chosen = [n for g in toolwork.parse_ranges(which, total) for n in g]
            for step, page in enumerate(chosen):
                if cancelled():
                    raise toolwork.Cancelled()
                say((number + step / max(1, len(chosen))) / len(files), "Пишу на странице")
                with pikepdf.open(edits.current) as document:
                    sheet = document.pages[page]
                    left, bottom, right, top = (float(v) for v in sheet.cropbox)
                    turned = int(sheet.obj.get("/Rotate", 0)) % 180
                size = (top - bottom, right - left) if turned else (right - left, top - bottom)
                if picture:
                    edits.stamp(page, *_image_stamp(picture, corner, size), size)
                else:
                    edits.stamp(page, _box(corner, size, text, points),
                                viewer.text_stamp(text, points, colour), size)
            target = convert.free_path(ctx["folder"], toolwork._stem(path) + " — с надписью", "pdf")
            edits.save(target)
            made.append(target)
        finally:
            edits.close()
    return made


def pdf_marks(files, args, say, cancelled, ctx):
    """Водяной знак наискосок и номера страниц на всех листах."""
    import pikepdf
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QPainter

    from ..viewers import pdf as viewer
    text, numbers = str(args.get("watermark") or "").strip()[:60], bool(args.get("numbers"))
    if not text and not numbers:
        raise toolwork.Failed("что поставить: водяной знак или номера страниц?")

    def drawer(page, total, wide, high):
        def draw(p, _):
            p.setRenderHint(QPainter.Antialiasing)
            face = QFont("Arial")
            if numbers:
                face.setPixelSize(10)
                p.setFont(face)
                p.setPen(QColor("#6B6358"))
                p.drawText(QRectF(0, high - 30, wide, 16), Qt.AlignCenter, f"{page + 1} / {total}")
            if text:
                p.translate(wide / 2, high / 2)
                p.rotate(-35)
                face.setPixelSize(max(8, int(min(wide, high) / max(4, len(text)) * 1.6)))
                face.setBold(True)
                p.setFont(face)
                p.setPen(QColor(200, 60, 40, 60))
                p.drawText(QRectF(-wide, -high / 2, wide * 2, high), Qt.AlignCenter, text)
        return draw

    made = []
    for number, path in enumerate(files):
        edits = viewer.Edits(path)
        try:
            total, sizes = len(edits.marks), []
            with pikepdf.open(edits.current) as document:
                for sheet in document.pages:
                    left, bottom, right, top = (float(v) for v in sheet.cropbox)
                    turned = int(sheet.obj.get("/Rotate", 0)) % 180
                    sizes.append((top - bottom, right - left) if turned else (right - left, top - bottom))
            for page, size in enumerate(sizes):
                if cancelled():
                    raise toolwork.Cancelled()
                say((number + page / total) / len(files), "Оформляю листы")
                edits.stamp(page, QRectF(), drawer(page, total, *size), size)
            tail = " — с водяным знаком" if text else " — с номерами"
            target = convert.free_path(ctx["folder"], toolwork._stem(path) + tail, "pdf")
            edits.save(target)
            made.append(target)
        finally:
            edits.close()
    return made


def _box(corner, size, text, points):
    from PySide6.QtCore import QRectF
    wide, high = size
    lines = text.split("\n")
    w = min(wide - 24, max(len(line) for line in lines) * points * .56)
    h = len(lines) * points * 1.25
    x = 36 if "left" in corner else wide - w - 36 if "right" in corner else (wide - w) / 2
    y = 36 if "top" in corner else high - h - 36 if "bottom" in corner else (high - h) / 2
    return QRectF(max(12, x), max(12, y), w, h)


def _image_stamp(path, corner, page):
    """(прямоугольник, рисовалка) для картинки-подписи: четверть ширины листа, пропорции свои."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage
    picture = QImage(path)
    if picture.isNull():
        raise toolwork.Failed("не открылась картинка подписи")
    wide, high = page
    w = wide * .25
    h = w * picture.height() / max(1, picture.width())
    if h > high * .2:
        w, h = w * high * .2 / h, high * .2
    x = 36 if "left" in corner else wide - w - 36 if "right" in corner else (wide - w) / 2
    y = 36 if "top" in corner else high - h - 36 if "bottom" in corner else (high - h) / 2
    return QRectF(x, y, w, h), lambda p, box: p.drawImage(box, picture)


# --- чтение вслух -----------------------------------------------------------
MOST_SPOKEN = 30000  # знаков: это уже около получаса речи
_SAPI = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$ru = $voice.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like $env:LOVI_LANG } | Select-Object -First 1
if ($ru) { $voice.SelectVoice($ru.VoiceInfo.Name) }
$voice.SetOutputToWaveFile($env:LOVI_WAV)
$voice.Speak([IO.File]::ReadAllText($env:LOVI_TXT, [Text.Encoding]::UTF8))
$voice.Dispose()
"""


def _plain_text(path):
    if not path.lower().endswith(".pdf"):
        with open(path, "rb") as file:
            raw = file.read(MOST_SPOKEN * 4)
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("cp1251", "replace")
    from PySide6.QtPdf import QPdfDocument
    document = QPdfDocument(None)
    try:
        if document.load(path) != QPdfDocument.Error.None_:
            raise toolwork.Failed("не открывается этот PDF (пароль или файл повреждён)")
        return "\n".join(document.getAllText(n).text() for n in range(document.pageCount()))
    finally:
        document.close()


def _say_to_file(text_file, wav, russian, platform=None):
    """Системный голос → звуковой файл. Ничего не качаем и в интернет не ходим."""
    import shutil
    import sys
    platform = platform or sys.platform
    if platform == "win32":
        env = dict(os.environ, LOVI_TXT=text_file, LOVI_WAV=wav, LOVI_LANG="ru*" if russian else "en*")
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SAPI], env
    if platform == "darwin":
        voice = ["-v", "Milena"] if russian else []
        return ["say", *voice, "-f", text_file, "-o", wav, "--data-format=LEI16@22050"], None
    tool = shutil.which("espeak-ng") or shutil.which("espeak")
    if not tool:
        raise toolwork.Failed("на этом компьютере нет системного голоса")
    return [tool, "-v", "ru" if russian else "en", "-f", text_file, "-w", wav], None


def read_aloud(files, args, say, cancelled, ctx):
    made = []
    for number, path in enumerate(files):
        text = _plain_text(path).strip()
        if not text:
            raise toolwork.Failed("в файле нет текста (скан без распознавания?)")
        if len(text) > MOST_SPOKEN:
            text = text[:MOST_SPOKEN]
            ctx["notes"].append("Файл длинный: озвучил первые страницы, около получаса.")
        russian = sum("а" <= c <= "я" for c in text.lower()) > sum("a" <= c <= "z" for c in text.lower())
        with tempfile.TemporaryDirectory() as temp:
            source, wav = os.path.join(temp, "text.txt"), os.path.join(temp, "voice.wav")
            with open(source, "w", encoding="utf-8") as file:
                file.write(text)
            command, env = _say_to_file(source, wav, russian)
            say((number + .1) / len(files), "Читаю вслух")
            process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       creationflags=convert.NO_WINDOW)
            while process.poll() is None:
                if cancelled():
                    process.kill()
                    process.wait()
                    raise toolwork.Cancelled()
                try:
                    process.wait(.3)
                except subprocess.TimeoutExpired:
                    pass
            if process.returncode or not os.path.isfile(wav):
                raise toolwork.Failed("системный голос не смог прочитать текст")
            target = convert.free_path(ctx["folder"], toolwork._stem(path) + " — вслух", "mp3")
            convert.run_ffmpeg([convert.tool(), "-y", "-v", "error", "-nostdin", "-i", wav,
                                "-b:a", "128k", "-progress", "pipe:1", target],
                               max(1.0, len(text) / 14), lambda v: say((number + .7 + v * .3) / len(files), "Сохраняю MP3"),
                               cancelled)
            made.append(target)
    return made


# --- CorelDRAW ---------------------------------------------------------------
def cdr_export(files, args, say, cancelled, ctx):
    """Вектор из макета через сам CorelDRAW (только Windows)."""
    from ..viewers import corel
    if not corel.available():
        raise toolwork.Failed("вектор из макета строит только сам CorelDRAW на Windows, а тут его нет")
    made = []
    cache = os.path.join(tempfile.gettempdir(), "lovi-cdr")
    for number, path in enumerate(files):
        say(number / len(files), "CorelDRAW открывает макет")
        try:
            ready = corel.export(path, cache, wanted=lambda: not cancelled())
        except corel.Busy:
            raise toolwork.Failed("CorelDRAW сейчас открыт: закрой его и повтори")
        except (OSError, subprocess.SubprocessError) as problem:
            raise toolwork.Failed(f"CorelDRAW не отдал вектор: {problem}")
        target = convert.free_path(ctx["folder"], toolwork._stem(path) + " — вектор", "pdf")
        with open(ready, "rb") as source, open(target, "wb") as out:
            out.write(source.read())
        made.append(target)
    return made


DOC_SOURCES, DOC_TARGETS = (".md", ".txt"), ("docx", "pdf", "txt")


def doc_convert(files, args, say, cancelled, ctx):
    """Документы переводит движок docxio: DOCX, Markdown, TXT и HTML в DOCX, PDF, TXT или Markdown.
    Таблицы XLSX и CSV — gridio (между собой и в PDF)."""
    from . import docs, officeskills
    target = str(args.get("format") or "pdf").lower().lstrip(".")
    target = "md" if target == "markdown" else target
    made = []
    for number, path in enumerate(files):
        if cancelled():
            break
        ext = os.path.splitext(path)[1].lower()
        if ext in officeskills.WORD_SOURCES and target in officeskills.WORD_TARGETS and ext != "." + target \
                and (ext not in DOC_SOURCES or target == "md"):
            say(number / len(files), "Перевожу документ")
            made.append(officeskills.word_convert(path, target, str(ctx["folder"])))
            continue
        if ext in (".xlsx", ".xlsm", ".csv", ".tsv") and target in ("xlsx", "csv", "pdf") and ext != "." + target:
            from ..office import gridio
            say(number / len(files), "Перевожу таблицу")
            out = docs._free(str(ctx["folder"]), toolwork._stem(path), target)
            try:
                book = gridio.load(path)
            except Exception:
                raise toolwork.Failed(f"{os.path.basename(path)} не открылась: файл повреждён или это не таблица") from None
            gridio.save(out, book)
            made.append(out)
            continue
        if ext not in DOC_SOURCES or target not in DOC_TARGETS or ext == "." + target:
            raise toolwork.Failed(f"{os.path.basename(path)} в {target.upper()} перевести нечем")
        say(number / len(files), "Собираю документ")
        with open(path, encoding="utf-8-sig", errors="replace") as source:
            text = source.read()
        made.append(docs.write(text, target, str(ctx["folder"]), toolwork._stem(path)))
    return made
