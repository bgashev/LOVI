"""Имена десяти голосов Supertonic. LOVIENNA и LOVIER — две главные персоны, выбранные на слух."""
import re

# номер голоса → (имя на экране, как это произнести)
VOICES = (("LOVIENNA", "Ловиенна"), ("Alma", "Альма"), ("Nora", "Нора"), ("Lia", "Лия"),
          ("Vera", "Вера"), ("Leo", "Лео"), ("Teo", "Тео"), ("LOVIER", "Ловиэр"),
          ("Mark", "Марк"), ("Adam", "Адам"))
PAIR = (0, 7)                                   # LOVIENNA, LOVIER
GROUPS = (("Женские", (1, 2, 3, 4)), ("Мужские", (5, 6, 8, 9)))


# Эмоциональность: (подпись, как писать ответ, приветствие). Отдельной «эмоции» у голоса нет:
# интонация берётся из слов и знаков, поэтому ползунок меняет то, как модель говорит.
MOODS = (
    ("Ровно", "Говори спокойно и сдержанно: короткие ровные фразы, без восклицаний.",
     "Это {name}. Я слушаю."),
    ("Тепло", "Говори тепло и дружелюбно.",
     "Это {name}. {glad} тебя слышать."),
    ("Живо", "Говори живо и с интересом: можно восклицания и короткие вопросы.",
     "Привет! Это {name}. {glad} тебя слышать! Что сегодня делаем?"),
    ("Ярко", "Говори очень эмоционально и увлечённо: восклицания, живые словечки вроде "
             "«ох», «ну надо же», «класс».",
     "О, привет-привет! Это {name}! Как же я {glad_low} тебя слышать! Ну, что творим сегодня?!"),
)
MOOD = 1


def tone(text, mood):
    """Ровный голос не должен подпрыгивать на восклицательных знаках."""
    return re.sub(r"!+", ".", text) if mood == 0 else text


def female(number):
    return number < 5


def name(number):
    return VOICES[number][0] if 0 <= number < len(VOICES) else f"Голос {number + 1}"


def persona(number, mood=MOOD, named=True):
    """Кем модель себя считает в созвоне и в каком настроении говорит."""
    kind = "женщина: говори о себе в женском роде" if female(number) \
        else "мужчина: говори о себе в мужском роде"
    who = f"Тебя зовут {name(number)}, ты" if named else "Ты"  # у персоны своё имя
    return f"{who} {kind}. {MOODS[mood][1]}"


def hello(number, mood=MOOD, who=None):
    glad = "Рада" if female(number) else "Рад"
    return MOODS[mood][2].format(name=who or VOICES[number][1], glad=glad, glad_low=glad.lower())


def pronounce(text):
    """Латинские имена персон голос читает по-русски правильно."""
    for shown, said in (VOICES[0], VOICES[7]):
        text = re.sub(rf"\b{shown}\b", said, text, flags=re.I)
    return text
