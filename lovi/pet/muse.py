"""Помощник конструктора: спрашивает одну деталь о персонаже. Умеет LOVI AI на этом компьютере, а без модели — запас вопросов.

Правила для модели жёсткие: только выдуманный персонаж и ответ одним JSON. Всё лишнее и чужое отсеиваем сами."""
import random

from . import loose, rights

RULES = """Ты помощник-конструктор персонажей для настольного питомца. Помогаешь придумать НОВОГО, выдуманного персонажа, проработанного и харизматичного.
Правила:
1. Никогда не предлагай известных персонажей, бренды, логотипы и настоящих людей.
2. Задай ОДИН короткий вопрос о детали, которой ещё не хватает: внешность, одежда, предмет, привычка, история.
3. Предложи три разных, неожиданных и наглядных варианта ответа, каждый не длиннее четырёх слов. Только то, что можно нарисовать.
4. Пиши по-русски.
5. Ответ — только JSON без пояснений: {"question": "...", "options": ["...", "...", "..."]}"""

SPARE = (("Что он всегда носит с собой?", ("потрёпанный блокнот", "кружку с какао", "старинный ключ")),
         ("Какая у него особая примета?", ("пятно в форме звезды", "заплатка на боку", "седая прядь на макушке")),
         ("Что у него на голове?", ("вязаная шапка с помпоном", "лётные очки", "венок из листьев")),
         ("Какая у него обувь?", ("жёлтые резиновые сапоги", "разные носки", "мягкие тапки-лапы")),
         ("Кто ему помогает?", ("крошечная птичка", "светлячок в банке", "жук в кармане")),
         ("Какая у него привычка?", ("жуёт травинку", "всё записывает", "поправляет воротник")),
         ("Что выглядывает из кармана?", ("свёрнутая карта", "печенье", "разноцветные карандаши")),
         ("Чем он гордится?", ("медалью из пуговицы", "пышным хвостом", "самодельным рюкзаком")))


def read(text):
    """Ответ модели → (вопрос, варианты) или None."""
    try:
        found = loose.objects(text)
    except (ValueError, RecursionError, loose.Deep):
        return None
    for data, _ in found:
        ask, options = data.get("question"), data.get("options")
        if not isinstance(ask, str) or not isinstance(options, list):
            continue
        ask = " ".join(ask.split())[:90]
        options = [" ".join(o.split())[:40] for o in options if isinstance(o, str) and o.strip() and not rights.found(o)][:3]
        if ask and len(options) >= 2 and not rights.found(ask):
            return ask, tuple(options)
    return None


def spare(asked):
    left = [q for q in SPARE if q[0] not in asked]
    return random.choice(left or SPARE)


def think(server, model, described, asked, cancelled):
    """Спросить модель (из фонового потока). None — не вышло, берём из запаса."""
    server.await_warm(model, lambda *a: None, cancelled)
    server.start(model, lambda *a: None, cancelled)
    ask = f"Персонаж пока такой:\n{described}\n\nУже спрашивали: {'; '.join(asked) or 'ничего'}. Задай следующий вопрос."
    return read(server.chat([{"role": "system", "content": RULES}, {"role": "user", "content": ask}], False, lambda *a: None, cancelled, temperature=.9)[0])
