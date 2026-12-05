"""Имена десяти голосов Supertonic. LOVIENNA и LOVIER — две главные персоны, выбранные на слух."""
import re

# номер голоса → (имя на экране, как это произнести)
VOICES = (("LOVIENNA", "Ловиенна"), ("Alma", "Альма"), ("Nora", "Нора"), ("Lia", "Лия"),
          ("Vera", "Вера"), ("Leo", "Лео"), ("Teo", "Тео"), ("LOVIER", "Ловиэр"),
          ("Mark", "Марк"), ("Adam", "Адам"))
PAIR = (0, 7)                                   # LOVIENNA, LOVIER
GROUPS = (("Женские", (1, 2, 3, 4)), ("Мужские", (5, 6, 8, 9)))


def female(number):
    return number < 5


def name(number):
    return VOICES[number][0] if 0 <= number < len(VOICES) else f"Голос {number + 1}"


def persona(number):
    """Кем модель себя считает в созвоне."""
    kind = "женщина: говори о себе в женском роде" if female(number) \
        else "мужчина: говори о себе в мужском роде"
    return f"Тебя зовут {name(number)}, ты {kind}."


def hello(number):
    ready = "Рада" if female(number) else "Рад"
    return f"Это {VOICES[number][1]}. {ready} тебя слышать."


def pronounce(text):
    """Латинские имена персон голос читает по-русски правильно."""
    for shown, said in (VOICES[0], VOICES[7]):
        text = re.sub(rf"\b{shown}\b", said, text, flags=re.I)
    return text
