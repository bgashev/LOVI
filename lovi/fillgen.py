"""Какая модель картинок из LOVI AI скачана и какую взять для «Нарисуй…» в чате.

Генеративная заливка и расширение кадра в фоторедакторе убраны (п.9, 14 дек 2026):
модели картинок остаются только для рисования в LOVI AI."""
from .llm import media

ORDER = ("flux2k", "zimage", "sd15")   # что выбирает «Авто»: лучшая из скачанных
SHORT = {"flux2k": "FLUX.2 klein", "zimage": "Z-Image Turbo", "sd15": "SD 1.5"}


def installed(store):
    """Скачанные модели картинок, лучшие первыми."""
    have = [m for m in media.IMAGE if store.path(m["key"])]
    rank = {key: i for i, key in enumerate(ORDER)}
    return sorted(have, key=lambda m: rank.get(m["key"], 99))


def choose(store, key="auto"):
    """Модель по ключу или лучшая скачанная («auto»). None, если подходящей нет."""
    have = installed(store)
    if key != "auto":
        found = next((m for m in have if m["key"] == key), None)
        if found:
            return found
    return have[0] if have else None
