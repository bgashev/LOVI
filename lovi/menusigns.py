"""Значки в выпадающих меню: один набор на всю программу. Значок берётся по названию строки."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

from .widgets import T

SIGNS = {
    # инструменты
    "Править в Photo": "photo", "Удалить фон": "cutout", "Увеличить изображение": "upscale",
    "Увеличить превью": "upscale", "Растр в вектор": "vector", "Превью в «Растр в вектор»": "vector",
    "Превью в фоторедактор": "photo", "Конвертировать": "convert", "Сжать": "compress", "Сжать в LOVI": "compress",
    "Аудиоредактор": "audio", "Анализ звука": "analysis", "Быстрая обрезка": "video", "Удалить голос": "voice",
    "Распаковать всё": "viewarchive", "Тон и темп": "tuner", "Эквалайзер": "analysis",
    # файл
    "Открыть…": "lens:folder", "Открыть файл…": "lens:folder", "Открыть": "lens:open", "Показать в папке": "lens:folder",
    "Показать в проводнике": "lens:folder", "Показать в Finder": "lens:folder", "Разобрать эту папку": "disk",
    "Копировать путь": "lens:copy", "Скопировать ссылку": "lens:link", "Скопировать хэш": "lens:copy",
    "Скопировать картинку": "lens:copy", "Сохранить PNG…": "lens:load", "Сохранить как…": "lens:load",
    "Новый архив": "lens:plus", "В корзину": "lens:trash", "Убрать…": "lens:trash", "Убрать из списка": "lens:close",
    "Отменить и убрать": "lens:close", "Повторить": "lens:retry", "Перепроверить файлы": "lens:retry",
    "Рядом с оригиналом": "lens:file", "Своя папка…": "lens:folder",
    # фото
    "Вписать в окно": "lens:fit", "Один к одному": "lens:marquee", "Слайд-шоу": "lens:slides",
    "Остановить слайд-шоу": "lens:stop", "Установить как": "lens:image", "Обои рабочего стола": "lens:screen",
    "Экран блокировки": "lens:phone",
    # плеер
    "Слова песни": "lens:voice", "Речь и слова": "lens:voice", "Главы и отметки": "lens:list", "Прослушивание": "lens:speaker",
    "Повторять отрезок": "lens:region",
    "Субтитры": "lens:subs", "Картинка": "lens:contrast", "Повторять": "lens:repeat", "Перемешать очередь": "lens:shuffle",
    "Кадр в PNG": "lens:camera", "Мини-плеер": "lens:window", "Во весь экран": "lens:fit", "Обычное окно": "lens:region",
    "Продолжить": "lens:play", "Пауза": "lens:pause",
    # PDF
    "Каждый лист отдельным файлом…": "split", "По диапазонам…": "order",
    # LOVI
    "Отправить на телефон": "lens:phone", "На телефон": "lens:phone",
    "Открывать такие файлы всегда в LOVI…": "lens:check", "Открывать .torrent и magnet в LOVI…": "lens:check",
    "Окно LOVI Studio": "lens:window",
}
# части фонового режима («part:…»): те же значки, что у переключателей «Оставлять после выхода» (alone.py)
PARTS = {
    "dock": "M3 14h18v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM6 16.5h.1M10 16.5h4M5 6h4v4H5zM15 6h4v4h-4z",
    "widgets": "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
    "pet": "M5 10V4l4 3h6l4-3v6a7 8 0 0 1 0 2a7 7 0 0 1-14 0a7 8 0 0 1 0-2zM9.5 12h.1M14.5 12h.1M11 15.5h2",
    "hotkey": "M13 3L5 14h6l-1 7l8-11h-6z",
    "lock": "M7 11h10a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2zM8 11V8a4 4 0 0 1 8 0v3M12 14.5v2",
}
STARTS = (("Звук: ", "lens:speaker"), ("Встроенные субтитры: ", "lens:subs"))
LOOK = "QMenu::item { padding: 8px 22px 8px 12px; } QMenu::icon { padding-left: 12px; }"


def name_of(title):
    title = title.split("\t")[0]
    if title.startswith(("lens:", "part:")) or title in ("qr", "exit"):
        return title                # значок назван прямо
    return SIGNS.get(title) or next((sign for start, sign in STARTS if title.startswith(start)), None)


def sign(title, ratio=1.0, colour=None):
    """Значок строки. Для незнакомой — пустое место той же ширины, чтобы подписи стояли в ряд."""
    from .llm import lens
    from .toolparts import draw_icon
    name = name_of(title)
    pix = QPixmap(int(20 * ratio), int(20 * ratio))
    pix.setDevicePixelRatio(ratio)
    pix.fill(Qt.transparent)
    if name:
        tone = QColor(colour or T["mu"])
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        if name == "exit":
            p.setPen(QPen(tone, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(11.5, 3.5), QPointF(4, 3.5), QPointF(4, 16.5), QPointF(11.5, 16.5)]))
            p.drawPolyline(QPolygonF([QPointF(13.5, 6.8), QPointF(16.8, 10), QPointF(13.5, 13.2)]))
            p.drawLine(QPointF(8.5, 10), QPointF(16.5, 10))
        elif name.startswith("part:"):
            from .hotkey.art import trace
            p.setPen(QPen(tone, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.translate(1, 1)
            p.scale(.75, .75)                       # рисунок в клетке 24, строка в клетке 20
            p.drawPath(trace(PARTS[name[5:]]))
        elif name.startswith("lens:"):
            lens.draw(p, name[5:], QPointF(10, 10), 18, tone)
        else:
            draw_icon(p, name, QPointF(10, 10), 18, tone, 1.3)
        p.end()
    return QIcon(pix)


def dress(menu):
    """Значки всем строкам готового меню, вложенным тоже. Включённые строки — цветом акцента."""
    ratio = menu.devicePixelRatioF()
    menu.setStyleSheet(LOOK + menu.styleSheet())
    for action in menu.actions():
        if action.isSeparator():
            continue
        on = action.isCheckable() and action.isChecked()
        if action.isCheckable():        # вместо галочки — цветной значок: два знака рядом не нужны
            action.setCheckable(False)
            if on:
                action.setText(action.text() + "  ·  вкл")
        if action.icon().isNull():
            action.setIcon(sign(action.text().split("  ·  ")[0], ratio, T["ac"] if on else None))
        if action.menu():
            dress(action.menu())
    return menu
