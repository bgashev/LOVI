"""Что могло пойти не так у «Диктовки везде»: заголовок, подсказка и кнопки для капсулы.

Без Qt: только тексты и решения, чтобы их можно было проверить тестом."""
import re
import sys
from dataclasses import dataclass, field

MAC = sys.platform == "darwin"
WARN, BAD, INFO, OK = "warn", "bad", "info", "ok"
TONES = {WARN: "#F5A524", BAD: "#FF8A70", INFO: "#9DB8FF", OK: "#43BC88"}
SIZE_MB = 520

# Системные настройки: (macOS, Windows)
LINKS = {
    "mic": ("x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
            "ms-settings:privacy-microphone"),
    "sound": ("x-apple.systempreferences:com.apple.preference.sound?input", "ms-settings:sound"),
    "keys": ("x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility", ""),
}


def link(name, mac=MAC):
    return LINKS[name][0 if mac else 1]


@dataclass
class Problem:
    kind: str
    tone: str
    icon: str
    title: str
    hint: str = ""
    actions: list = field(default_factory=list)   # [(надпись, действие)], первая — главная
    soft: bool = False      # подсказка, а не ошибка: уходит сама
    stay: float = 0.0       # сколько секунд держать мягкую подсказку
    share: float = -1.0     # ход скачивания 0…1; меньше нуля — полоски нет

    @property
    def colour(self):
        return TONES[self.tone]


def sentence(text):
    text = (text or "").strip().rstrip(".")
    return text[:1].upper() + text[1:] if text else ""


def describe(kind, mac=MAC, key="Ctrl + Пробел", mic="", detail="", partial=0, line="", share=-1.0,
             back=""):
    """Капсула для случая kind. partial — сколько байт модели уже лежит на диске."""
    if kind == "nomodel":
        if partial > 0:
            left = max(1, SIZE_MB - round(partial / 1e6))
            return Problem(kind, WARN, "download", "Модель речи скачана не до конца",
                           f"Осталось {left} МБ. Докачаю с того же места, дальше всё работает "
                           "без интернета.", [(f"Докачать · {left} МБ", "download")])
        return Problem(kind, WARN, "download", "Нужна модель речи",
                       f"Скачаю один раз, {SIZE_MB} МБ. Дальше диктовка работает без интернета.",
                       [(f"Скачать · {SIZE_MB} МБ", "download")])
    if kind == "broken":
        return Problem(kind, BAD, "broken", "Модель речи не открылась",
                       f"Файлы недокачались или испортились. Скачаю заново, {SIZE_MB} МБ.",
                       [("Скачать заново", "download")])
    if kind == "denied":
        hint = ("macOS не разрешила LOVI Studio слушать микрофон. Включи его в "
                "«Конфиденциальность → Микрофон»." if mac else
                "Windows не даёт программам слушать микрофон. Включи доступ в параметрах.")
        return Problem(kind, BAD, "lock", "Нет доступа к микрофону", hint,
                       [("Открыть настройки", "open:mic")])
    if kind == "nomic":
        return Problem(kind, WARN, "plug", "Микрофон не найден",
                       "Подключи микрофон или наушники с ним. Если он уже подключён, выбери его "
                       "входом в настройках звука.",
                       [("Настройки звука", "open:sound"), ("Проверить", "check:nomic")])
    if kind == "busy":
        return Problem(kind, WARN, "micoff", "Микрофон занят другой программой",
                       "Часто это созвон или запись. Закрой её или возьми другой микрофон.",
                       [("Выбрать микрофон", "pick"), ("Проверить", "check:busy")])
    if kind == "silent":
        name = f"Микрофон «{mic}»" if mic else "Микрофон"
        if mac:
            return Problem(kind, WARN, "mute", "Тебя не слышно",
                           f"{name} молчал всю запись. Возможно, на нём выключен звук или выбран "
                           "не тот вход.", [("Выбрать микрофон", "pick")])
        return Problem(kind, WARN, "mute", "Тебя не слышно",
                       f"{name} молчал всю запись. Возможно, выбран не тот вход или Windows "
                       "закрыл к нему доступ.",
                       [("Выбрать микрофон", "pick"), ("Доступ", "open:mic")])
    if kind == "stuck":
        return Problem(kind, INFO, "clock", "Распознавание не ответило",
                       f"Компьютер был сильно занят, запись сброшена. Зажми {key} и скажи ещё раз.",
                       soft=True, stay=7)
    if kind == "hotkey":
        if mac:
            return Problem(kind, BAD, "key", "Нужен «Универсальный доступ»",
                           "Без него macOS не даёт LOVI слышать клавишу в других окнах. "
                           "Включи LOVI Studio в списке.",
                           [("Открыть настройки", "open:keys"), ("Проверить", "check:hotkey")])
        return Problem(kind, BAD, "key", f"Сочетание {key} не сработало",
                       "Похоже, его заняла другая программа. Выбери другое сочетание.",
                       [("Сменить клавишу", "key"), ("Проверить", "check:hotkey")])
    if kind == "part":
        return Problem(kind, BAD, "puzzle", "Не хватает части LOVI Studio",
                       "Компонент распознавания речи не установился. Обычно помогает обновление "
                       "программы.", [("Проверить обновление", "update")])
    if kind == "offline":
        return Problem(kind, WARN, "wifi", "Нет интернета",
                       "Скачанное не потеряется. Нажми «Продолжить», когда сеть вернётся.",
                       [("Продолжить", "download")])
    if kind == "nospace":
        return Problem(kind, BAD, "disk", "Не хватит места на диске",
                       f"{sentence(detail) or 'Модели не хватает места'}. Освободи место или "
                       "перенеси модели на другой диск в «AI Модели».", [("Повторить", "download")])
    if kind == "dlfail":
        return Problem(kind, BAD, "download", "Скачать не получилось",
                       f"{sentence(detail) or 'Хранилище не ответило'}.", [("Повторить", "download")])
    if kind == "failed":
        return Problem(kind, BAD, "alert", "Распознавание не получилось",
                       f"{sentence(detail) or 'Что-то сломалось внутри'}. Зажми {key} и попробуй ещё раз.",
                       soft=True, stay=8)
    if kind == "chat":
        return Problem(kind, INFO, "chat", "Уже слушаю в LOVI AI",
                       "Договори там или нажми микрофон в чате, чтобы закончить.", soft=True, stay=3)
    if kind == "prev":
        return Problem(kind, INFO, "pen", "Дописываю прошлую фразу",
                       "Секунду, и можно говорить дальше.", soft=True, stay=2.5)
    # --- промежуточные состояния после кнопок ---------------------------------------------
    if kind == "loading":
        percent = f" · {round(share * 100)}%" if share >= 0 else ""
        return Problem(kind, INFO, "download", "Скачиваю модель речи" + percent,
                       line or "Можно закрыть, скачаю в фоне.", [("Остановить", "stop")],
                       share=max(share, 0.0))
    if kind == "ready":
        return Problem(kind, OK, "ok", "Готово, можно говорить", f"Зажми {key} в любом окне.",
                       soft=True, stay=3.5)
    if kind == "micset":
        return Problem(kind, OK, "mic", f"Микрофон: {mic}" if mic else "Микрофон выбран",
                       f"Запомнил. Зажми {key} и проверь.", soft=True, stay=3.5)
    if kind == "pick":
        return Problem(kind, WARN, "mic", "Какой микрофон взять?", "", [])
    if kind == "opened":
        return Problem(kind, INFO, "gear", "Открыл настройки",
                       "Включи доступ и вернись. Капсула подождёт здесь.",
                       [("Проверить", f"check:{back}")])
    raise KeyError(kind)


DOWNLOAD_LOST = re.compile(r"связь оборвалась|не целиком|нет связи", re.I)


def classify(message):
    """Текст ошибки распознавания или скачивания → (случай, подробность)."""
    text = (message or "").strip()
    low = text.lower()
    if "дописываю прошлую" in low:
        return "prev", ""
    if "микрофон не найден" in low:
        return "nomic", ""
    if "не получилось открыть микрофон" in low:
        return "busy", ""
    if "не хватает компонента" in low:
        return "part", ""
    if "модель распознавания" in low and ("не открылась" in low or "повреждена" in low):
        return "broken", ""
    if "не хватит места" in low:
        return "nospace", text
    if DOWNLOAD_LOST.search(low):
        return "offline", ""
    return "failed", text


def classify_download(message):
    kind, detail = classify(message)
    return (kind, detail) if kind in ("nospace", "offline") else ("dlfail", message)
