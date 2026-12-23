"""Значки в выпадающих меню: один набор на всю программу. Значок берётся по названию строки."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from .widgets import T

SIGNS = {
    # инструменты
    "Править в LOVI Photo": "photo", "Удалить фон": "cutout", "Увеличить изображение": "upscale",
    "Увеличить превью": "upscale", "Растр в вектор": "vector", "Превью в «Растр в вектор»": "vector",
    "Превью в фоторедактор": "photo", "Конвертировать": "convert", "Сжать": "compress", "Сжать в LOVI": "compress",
    "Обрезать звук": "audio", "Анализ звука": "analysis", "Быстрая обрезка": "video", "Удалить голос": "voice",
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
    "Субтитры": "lens:subs", "Картинка": "lens:contrast", "Повторять": "lens:repeat", "Перемешать очередь": "lens:shuffle",
    "Кадр в PNG": "lens:camera", "Мини-плеер": "lens:window", "Во весь экран": "lens:fit", "Обычное окно": "lens:region",
    "Продолжить": "lens:play", "Пауза": "lens:pause",
    # PDF
    "Каждый лист отдельным файлом…": "split", "По диапазонам…": "order",
    # LOVI
    "Спросить LOVI AI про файл": "star", "Отправить на телефон": "lens:phone", "На телефон": "lens:phone",
    "Открывать такие файлы всегда в LOVI…": "lens:check", "Открывать .torrent и magnet в LOVI…": "lens:check",
    "Окно LOVI Studio": "lens:window",
}
STARTS = (("Звук: ", "lens:speaker"), ("Встроенные субтитры: ", "lens:subs"))
LOOK = "QMenu::item { padding: 8px 22px 8px 12px; } QMenu::icon { padding-left: 12px; }"


def name_of(title):
    title = title.split("\t")[0]
    return SIGNS.get(title) or next((sign for start, sign in STARTS if title.startswith(start)), None)


def sign(title, ratio=1.0, colour=None):
    """Значок строки. Для незнакомой — пустое место той же ширины, чтобы подписи стояли в ряд."""
    from .genfill import sparkle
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
        if name == "star":
            sparkle(p, QPointF(10, 10), 17, T["ac"])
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
