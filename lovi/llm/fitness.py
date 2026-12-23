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
                   "Самая медленная из семи"),
    "gemma4-26b": ("gem", "Большая, но шустрая", "Лучший язык из всех семи", "Нужно от 24 ГБ памяти"),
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
    if key in FACTS:
        return FACTS[key][0]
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
    if key in FACTS:
        _, orders, tongue, wits = FACTS[key]
        rows = [("Команды", orders), ("Язык", (tongue - 45) * 2.2), ("Знания", (wits - 50) * 2.8)]
    tokens, _ = speed(key, notes)
    if tokens:
        rows.append(("Скорость", pace(tokens)))
    return [(name, max(0.0, min(100.0, value))) for name, value in rows]


def score(key, balance, room, notes=None):
    """balance 0 — быстрее, 1 — умнее; room — "ok", "tight", "no" по памяти."""
    if key not in FACTS:
        return -1.0
    _, orders, tongue, wits = FACTS[key]
    mind = .48 * orders + .35 * (tongue - 55) * 3 + .25 * (wits - 50) * 2.8
    fast = pace(speed(key, notes)[0]) * 1.1
    return (fast * (1 - balance) + mind * balance) * {"ok": 1, "tight": .8}.get(room, .1)
