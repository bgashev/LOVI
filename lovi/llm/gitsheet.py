"""«Навыки из GitHub»: слова или ссылка → лучшие репозитории → файлы → проверка → добавить.
В сеть идём только по нажатию «Найти»; скачивается один лишь текст, код не запускается."""
import math
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QLineEdit, QWidget

from ..parts import font
from ..widgets import T
from . import github, lens, sure
from .personaui import Panel, label, pick, row_of, tile

PROFESSIONS = ("Маркетолог", "Копирайтер", "Дизайнер", "Музыкант", "Программист", "Переводчик")
CHECKED = 15   # столько файлов качаем и проверяем сразу


class Dots(QWidget):
    """Ожидание: сетка точек с волной и подпись, что происходит сейчас."""

    def __init__(self, text=""):
        super().__init__()
        self.text = text
        self.setFixedHeight(96)
        self.born = time.monotonic()
        self.clock = QTimer(self, interval=16)
        self.clock.timeout.connect(self.update)
        self.clock.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        age = time.monotonic() - self.born
        cols, rows, gap = 13, 3, 14
        x0 = self.width() / 2 - (cols - 1) * gap / 2
        for r in range(rows):
            for c in range(cols):
                wave = (math.sin(age * 3.2 - c * .5 - r * .9) + 1) / 2
                dot = QColor(T["ac"])
                dot.setAlphaF(.15 + .85 * wave)
                p.setPen(Qt.NoPen)
                p.setBrush(dot)
                size = 1.6 + 2.2 * wave
                p.drawEllipse(QPointF(x0 + c * gap, 18 + r * gap), size, size)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(0, 58, self.width(), 30), Qt.AlignCenter, self.text)
        p.end()


class FileRow(QAbstractButton):
    """Файл-навык: кружок-галочка, имя, путь и размер, метка «чисто / подозрительный»."""

    def __init__(self, entry, on, slot):
        super().__init__()
        self.entry = entry
        self.setCheckable(True)
        QAbstractButton.setChecked(self, on)
        self.setFixedHeight(58)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda _=False: slot())
        self.shine = 1.0 if on else 0.0

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        e, on = self.entry, self.isChecked()
        box = QRectF(self.rect()).adjusted(1, 2, -1, -2)
        p.setPen(QPen(QColor(T["fg"]) if on else QColor(T["line"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 18, 18)
        ring = QRectF(box.left() + 14, box.center().y() - 11, 22, 22)
        p.setPen(QPen(QColor(T["fg"] if on else T["mu"]), 1.5))
        p.setBrush(QColor(T["fg"]) if on else Qt.NoBrush)
        p.drawEllipse(ring)
        if on:
            lens.draw(p, "check", ring.center(), 15, QColor(T["bg"]), 2.4)
        tag = "подозрительный" if e["warn"] else "чисто"
        metrics = QFontMetrics(font(11))
        wide = metrics.horizontalAdvance(tag) + 22
        pill = QRectF(box.right() - wide - 12, box.center().y() - 12, wide, 24)
        tone = QColor(T["bad"] if e["warn"] else T["ok"])
        fill = QColor(tone)
        fill.setAlpha(34)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(pill, 12, 12)
        p.setPen(tone)
        p.setFont(font(11))
        p.drawText(pill, Qt.AlignCenter, tag)
        text = QRectF(ring.right() + 12, box.top() + 8, pill.left() - ring.right() - 20, 22)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(text, Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(font(14)).elidedText(e["name"], Qt.ElideRight, int(text.width())))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        note = f"{e['path']} · {max(1, e['size'] // 1024)} КБ"
        p.drawText(text.translated(0, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(font(11, False)).elidedText(note, Qt.ElideMiddle, int(text.width())))
        p.end()


class GitSheet(Panel):
    got = Signal(int, str, object, str)

    def __init__(self, host, wizard):
        super().__init__(host)
        self.wizard = wizard
        self.query, self.state, self.status = "", "ask", ""
        self.repos, self.repo, self.entries, self.picked, self.view = [], None, [], set(), -1
        self.round = 0
        self.got.connect(self.arrived)

    def show_for(self):
        self.query, self.state, self.status = "", "ask", ""
        self.repos, self.entries, self.picked, self.view = [], [], set(), -1
        self.round += 1
        self.open()
        self.build()

    def closed(self):
        self.round += 1   # ответы опоздавших запросов больше никому не нужны
        self.wizard.build()

    # --- экран ---
    def build(self):
        column = self.fresh()
        self.title.setText("Навыки из GitHub")
        field = QLineEdit(self.query)
        field.setObjectName("field")
        field.setPlaceholderText("Например: маркетолог — или ссылка на репозиторий")
        field.textChanged.connect(lambda text: setattr(self, "query", text))
        field.returnPressed.connect(self.go)
        column.addLayout(row_of(field, lens.capsule("Найти", "go", self.go), stretch=False))
        column.addWidget(label("Напиши, что ищешь, или вставь ссылку на репозиторий, папку или файл. "
                               "Скачивается только текст, программы не запускаются.", "hint", True))
        if self.state in ("ask", "repos"):
            column.addLayout(self.chips())
        if self.state == "wait":
            self.dots = Dots(self.status)
            column.addWidget(self.dots)
        elif self.state == "repos":
            self.show_repos(column)
        elif self.state == "files":
            self.show_files(column)
        elif self.status:
            column.addWidget(label(self.status, "hint", True))
        column.addStretch()
        if self.state == "files":
            self.foot.addWidget(label(f"Выбрано: {len(self.picked)}", "muted"))
            self.foot.addStretch()
            self.foot.addWidget(lens.capsule("Назад", "soft", self.back))
            add = lens.capsule(f"Добавить {len(self.picked)}" if self.picked else "Добавить", "go",
                               self.add)
            add.setEnabled(bool(self.picked))
            self.foot.addWidget(add)
        else:
            self.foot.addStretch()
            self.foot.addWidget(lens.capsule("Закрыть", "soft", self.dismiss))

    def chips(self):
        from PySide6.QtWidgets import QGridLayout
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, name in enumerate(PROFESSIONS):
            chip = pick(name, False, lambda name=name: self.fill(name))
            grid.addWidget(chip, i // 3, i % 3)
        return grid

    def fill(self, name):
        self.query = name
        self.go()

    def show_repos(self, column):
        column.addWidget(label(f"Искал: «{github.english(self.query)}» · лучшие по звёздам", "muted"))
        if not self.repos:
            column.addWidget(label("Ничего не нашёл: попробуй другие слова или вставь ссылку.",
                                   "hint", True))
        for i, r in enumerate(self.repos[:6]):
            note = f"{r['about'][:130]}\nЗвёзд: {r['stars']:,} · {r['license']}".replace(",", " ")
            column.addWidget(tile("link", f"{i + 1}. {r['full']}", note,
                                  lens.capsule("Открыть", "soft", lambda r=r: self.open_repo(r))))

    def show_files(self, column):
        r = self.repo
        column.addWidget(tile("folder", r["full"],
                              f"ветка {r['branch']} · найдено файлов: {len(self.entries)}"
                              + (f" · показаны первые {CHECKED}" if r.get("more") else "")))
        if not self.entries:
            column.addWidget(label("Подходящих текстовых файлов (.md, .txt) не нашёл.", "hint", True))
        for i, e in enumerate(self.entries):
            column.addWidget(FileRow(e, i in self.picked, lambda i=i: self.toggle(i)))
        if self.view >= 0:
            e = self.entries[self.view]
            column.addWidget(label(e["preview"], "hint", True))
            if e["warn"]:
                column.addWidget(label("Осторожно: навык " + e["warn"] + ". Лучше не добавлять.", "hint", True))

    # --- действия ---
    def go(self):
        text = self.query.strip()
        if not text:
            return
        self.round += 1
        mark = self.round
        self.state, self.status = "wait", "Подключаюсь к GitHub…"
        self.build()
        link = github.parse(text)

        def work():
            try:
                with github.asked():
                    if link:
                        full, branch, path = link
                        self.got.emit(mark, "files", self.load(full, branch, path, mark), "")
                    else:
                        self.got.emit(mark, "repos", github.search(text), "")
            except Exception as problem:
                self.got.emit(mark, "error", None, f"Не получилось достучаться до GitHub: {problem}")

        threading.Thread(target=work, daemon=True).start()

    def open_repo(self, r):
        self.round += 1
        mark = self.round
        self.state, self.status = "wait", "Читаю список файлов…"
        self.build()

        def work():
            try:
                with github.asked():
                    self.got.emit(mark, "files", self.load(r["full"], r["branch"], "", mark, r), "")
            except Exception as problem:
                self.got.emit(mark, "error", None, f"Не получилось: {problem}")

        threading.Thread(target=work, daemon=True).start()

    def load(self, full, branch, path, mark, repo=None):
        """Список файлов репозитория и их тексты для проверки (в фоне)."""
        branch, found = github.files(full, branch, path)
        self.got.emit(mark, "note", None, "Проверяю текст…")
        head = found[:CHECKED]

        def one(f):
            data = github.fetch(full, branch, f["path"])
            text = data.decode("utf-8-sig", "replace")
            return {"path": f["path"], "size": f["size"] or len(data), "data": data,
                    "name": github.filename(f["path"], full), "warn": github.risky(data),
                    "preview": " ".join(text.split())[:260]}

        with ThreadPoolExecutor(6) as pool:
            entries = list(pool.map(one, head))
        info = dict(repo or {"full": full, "branch": branch})
        info["more"] = len(found) > CHECKED
        return {"repo": info, "entries": entries}

    def arrived(self, mark, kind, data, error):
        if mark != self.round:
            return
        if kind == "note":
            self.status = error
            if self.state == "wait" and getattr(self, "dots", None):
                self.dots.text = error
            return
        if kind == "repos":
            self.repos, self.state = data, "repos"
        elif kind == "files":
            self.repo, self.entries = data["repo"], data["entries"]
            self.picked = {i for i, e in enumerate(self.entries) if not e["warn"]}
            self.picked = set(sorted(self.picked)[:3]) if len(self.picked) > 3 else self.picked
            self.view = -1
            self.state = "files"
        else:
            self.state, self.status = "ask", error
        self.build()

    def toggle(self, i):
        self.picked ^= {i}
        self.view = i
        self.build()

    def back(self):
        self.state = "repos" if self.repos else "ask"
        self.build()

    def add(self):
        chosen = [self.entries[i] for i in sorted(self.picked)]
        if any(e["warn"] for e in chosen):
            sure.Ask(self.window(), "Есть подозрительные навыки",
                     "Они просят модель игнорировать правила или слать данные наружу. Добавить всё равно?",
                     "Добавить", "Назад", lambda: self.put(chosen), danger=True)
        else:
            self.put(chosen)

    def put(self, chosen):
        item = self.wizard.item
        problem = ""
        for e in chosen:
            folder = tempfile.mkdtemp(prefix="lovi-skill-")
            path = os.path.join(folder, e["name"])
            with open(path, "wb") as file:
                file.write(e["data"])
            try:
                self.host.book.attach(item, path)
                item["skills"][-1]["src"] = f"github.com/{self.repo['full']}/{e['path']}"
            except (ValueError, OSError) as error:
                problem = f"{e['name']}: {error}"
        self.host.book.save()
        self.dismiss()
        if problem:
            self.host.page.box.say(problem)


class WriteSheet(Panel):
    """Свой навык текстом: название и правила; тот же лист правит уже написанный."""

    def __init__(self, host, wizard):
        super().__init__(host)
        self.wizard, self.old, self.name, self.text, self.note = wizard, "", "", "", ""

    def show_for(self, old=""):
        self.old, self.note = old, ""
        item = self.wizard.item
        self.name = old.rsplit(".", 1)[0].replace("-", " ") if old else ""
        self.text = self.host.book.skill_text(item, old) if old else ""
        self.open()
        self.build()

    def closed(self):
        self.wizard.build()

    def build(self):
        from PySide6.QtWidgets import QPlainTextEdit
        column = self.fresh()
        self.title.setText("Правка навыка" if self.old else "Свой навык")
        column.addWidget(label("НАЗВАНИЕ"))
        name = QLineEdit(self.name)
        name.setObjectName("field")
        name.setMaxLength(40)
        name.setPlaceholderText("Например: Радиоролик 30 секунд")
        name.textChanged.connect(lambda text: setattr(self, "name", text))
        column.addWidget(name)
        column.addWidget(label("ЧТО ПЕРСОНА ДОЛЖНА ДЕЛАТЬ"))
        area = QPlainTextEdit(self.text)
        area.setObjectName("field")
        area.setPlaceholderText("Пиши как инструкцию: «Когда просят ролик, сначала уточни...»\n"
                                "Шаги, формат ответа, чего избегать.")
        area.setFixedHeight(280)
        area.setTabChangesFocus(True)
        area.textChanged.connect(lambda: setattr(self, "text", area.toPlainText()))
        column.addWidget(area)
        column.addWidget(label("Навык хранится на этом компьютере обычным текстом. Его можно "
                               "будет поправить здесь же.", "hint", True))
        if self.note:
            column.addWidget(label(self.note, "hint", True))
        column.addStretch()
        self.foot.addStretch()
        self.foot.addWidget(lens.capsule("Отмена", "soft", self.dismiss))
        self.foot.addWidget(lens.capsule("Сохранить", "go", self.save))

    def save(self):
        try:
            self.host.book.write(self.wizard.item, self.name, self.text, self.old)
        except (ValueError, OSError) as problem:
            self.note = str(problem)
            return self.build()
        self.dismiss()
