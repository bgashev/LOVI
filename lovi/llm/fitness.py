"""Какая модель подойдёт: сила по открытым тестам и скорость на этом компьютере.

Сила — цифры разработчиков: TAU2 (модель пользуется чужими инструментами — это наши команды),
MMMLU (экзамен на разных языках), MMLU-Pro (знания). Условия у Qwen и Google чуть разные.
Скорость сначала прикидываем по весу, а после первых ответов считаем от настоящего замера."""
import math

from . import catalog

# ключ: (сколько ГБ читается на каждое слово, команды, язык, знания)
FACTS = {
    "qwen35-2b": (1.3, 48.8, 63.1, 66.5),
    "gemma4-e2b": (1.4, 24.5, 67.4, 60.0),
    "qwen35-4b": (2.7, 79.9, 76.1, 79.1),
    "gemma4-e4b": (2.9, 42.2, 76.6, 69.4),
    "qwen35-9b": (5.6, 79.1, 81.2, 82.5),
    "gemma4-12b": (7.2, 69.0, 83.4, 77.2),
    "gemma4-26b": (3.1, 68.2, 86.3, 82.6),   # смесь экспертов: на слово читается малая часть
}
# у остальных честных цифр нет: берём свои оценки 1–5 из каталога. Сколько ГБ читается на слово у смесей экспертов:
MIXED = {"gpt-oss-20b": 2.4, "qwen4-35b": 2.2, "qwen36-35b": 2.0}


def facts(key):
    """(ГБ на слово, команды, язык, знания): цифры разработчиков или свои оценки в той же шкале. None — не знаем."""
    if key in FACTS:
        return FACTS[key]
    marks, model = catalog.RATES.get(key), catalog.find(key)
    if not marks or not model:
        return None
    texts, russian, code, mind, _ = marks
    return MIXED.get(key, model["gb"]), 10.0 * (code + mind), 45 + (texts + russian) * 10 / 2.2, 50 + mind * 20 / 2.8


# ключ: (значок, одной строкой, чем хороша, что учесть)
WORDS = {
    "qwen35-2b": ("bolt", "Мгновенно на любом компьютере", "Короткие ответы и простые команды",
                  "Путается в длинных цепочках"),
    "gemma4-e2b": ("drop", "Самая лёгкая от Google", "Быстро сократить текст",
                   "Команды LOVI понимает плохо"),
    "qwen35-4b": ("scale", "Понимает команды не хуже старшей", "Команды, цепочки, вопросы",
                  "Важные факты проверяй"),
    "gemma4-e4b": ("pen", "Лёгкая для работы с текстом", "Переписать, сократить, перевести",
                   "В командах LOVI слабее Qwen"),
    "qwen35-9b": ("star", "Основная модель LOVI AI", "И тексты, и команды, и документы",
                  "Без видеокарты неторопливая"),
    "gemma4-12b": ("book", "Сильный язык для длинных текстов", "Статьи, сценарии, переводы",
                   "Отвечает неторопливо"),
    "gemma4-26b": ("gem", "Большая, но шустрая", "Очень сильный язык", "Нужно от 24 ГБ памяти"),
    "qwen35-08b": ("bolt", "Самая лёгкая", "Старый ноутбук, самые простые просьбы", "Часто ошибается"),
    "tlite-8b": ("pen", "Живой русский язык", "Русские тексты и команды", "Казахский знает слабо"),
    "qolda-5b": ("book", "Казахский на слабом ПК", "Казахский, русский и английский", "Для длинных текстов лучше 9B"),
    "qolda-9b": ("book", "Казахский, русский, английский", "Двуязычные тексты и переводы", "Важный перевод покажи носителю"),
    "gpt-oss-20b": ("scale", "Рассуждения и код", "Расчёты, логика, код", "Русский средний"),
    "qwen38-27b": ("star", "Свежая и сильная", "Тексты, код, рассуждения", "Нужен мощный компьютер"),
    "gemma4-31b": ("gem", "Старшая от Google", "Самые связные длинные тексты", "Медленная, нужно 32 ГБ памяти"),
    "qwen4-35b": ("star", "Новинка декабря", "Большие задачи и длинные документы", "Нужен быстрый SSD: часть модели живёт на диске"),
    "muse-30b": ("star", "Для большой видеокарты", "Сложный код и длинные задачи", "Без видеокарты очень медленная"),
}
PLAIN = 26.0       # ГБ/с: обычная память ноутбука, пока своих замеров нет
KEY = "llm_speed"  # настройка: {"slow": считал ли процессор, "seen": {модель: токенов в секунду}}


def remember(notes, key, speed, slow):
    """Новый замер. Сменилось железо (видеокарта ↔ процессор) — старые замеры не годятся."""
    notes = notes if isinstance(notes, dict) else {}
    seen = dict(notes.get("seen") or {}) if notes.get("slow") == bool(slow) else {}
    old = seen.get(key)
    seen[key] = round(speed if not old else old * .5 + speed * .5, 2)
    return {"slow": bool(slow), "seen": seen}


def heavy(key):
    """Сколько ГБ читается на слово; у незнакомой модели — весь её вес."""
    known = facts(key)
    if known:
        return known[0]
    model = catalog.find(key)
    return model["gb"] if model else 0.0


def weight(key):
    model = catalog.find(key)
    return model["gb"] if model else heavy(key)


def speed(key, notes=None):
    """(токенов в секунду, измерено ли). 0 — сказать нечего."""
    seen = (notes or {}).get("seen") or {}
    if seen.get(key):
        return seen[key], True
    need = heavy(key)
    if not need:
        return 0.0, False
    known = [(weight(k), heavy(k) * v) for k, v in seen.items() if v and heavy(k)]
    if not known:
        return PLAIN / need, False
    size, pace = max(known)                # самая тяжёлая из проверенных ближе всего к правде
    if pace > 2 * PLAIN and weight(key) > size:   # видеокарта: что не влезет, досчитает процессор
        fits = size / weight(key)
        return 1 / (need * fits / pace + need * (1 - fits) / PLAIN), False
    return pace / need, False


def words(tokens):
    """Слов в секунду: русское слово — примерно два токена."""
    return max(1, round(tokens / 2))


def pace(tokens):
    """Скорость на шкале 0…100 (логарифм: разница 2 и 4 заметнее, чем 40 и 42)."""
    return max(4.0, min(100.0, math.log(max(tokens, .1) / 2) / math.log(60) * 100))


def bars(key, notes=None):
    """[(подпись, 0…100)]; у модели без замеров — только скорость."""
    rows = []
    known = facts(key)
    if known:
        _, orders, tongue, wits = known
        rows = [("Команды", orders), ("Язык", (tongue - 45) * 2.2), ("Знания", (wits - 50) * 2.8)]
    tokens, _ = speed(key, notes)
    if tokens:
        rows.append(("Скорость", pace(tokens)))
    return [(name, max(0.0, min(100.0, value))) for name, value in rows]


def score(key, balance, room, notes=None):
    """balance 0 — быстрее, 1 — умнее; room — "ok", "tight", "no" по памяти."""
    known = facts(key)
    if known is None:
        return -1.0
    _, orders, tongue, wits = known
    mind = .48 * orders + .35 * (tongue - 55) * 3 + .25 * (wits - 50) * 2.8
    fast = pace(speed(key, notes)[0]) * 1.1
    return (fast * (1 - balance) + mind * balance) * {"ok": 1, "tight": .8}.get(room, .1)


def plain(keys, advised, room, mine="", notes=None):
    """Обычный выбор для тех, кто не разбирается: {ключ: (место, значок, для чего, почему)}. Не больше четырёх-пяти."""
    fits = [k for k in keys if k != mine and room(k) != "no"]
    out, taken = {}, {advised}

    def take(place, sign, title, line, found):
        found = [k for k in found if k not in taken]
        if found:
            taken.add(found[0])
            out[found[0]] = place, sign, title, line

    if advised in keys:
        out[advised] = 1, "ai", "На каждый день", "Тексты, вопросы и команды. Подойдёт почти всем"
    chat = [k for k in fits if k in FACTS]       # советуем только из проверенных
    light = [k for k in chat if weight(k) < weight(advised)]
    heavy_ = [k for k in chat if weight(k) > weight(advised)]
    take(0, "bolt", "Быстрая", "Отвечает сразу, для простых просьб", sorted(light, key=lambda k: -score(k, 0, room(k), notes)))
    take(2, "wand", "Самая умная", "Длинные тексты и сложные вопросы, отвечает дольше", sorted(heavy_, key=lambda k: -score(k, 1, room(k), notes)))
    take(3, "globe", "Казахский язык", "Пишет и переводит на казахский, русский и английский",
         sorted((k for k in fits if k in catalog.KAZAKH), key=lambda k: (room(k) != "ok", -weight(k))))
    if mine and mine not in out and mine in keys:
        out[mine] = 4, "ok", "Твоя сейчас", "Модель, которая уже работает в LOVI AI"
    return out
