"""Модели LOVI AI кроме чатовой: таких больше нет, остались пустые списки и проверка запретного."""
import re

# Рисование, озвучка, музыка, видео и отдельные модели чтения текста убраны. Что от них осталось
# на диске, перечислено в catalog.LEGACY: LOVI AI просит это удалить.
IMAGE = ()

KINDS = {}


# Сексуальное с участием детей не рисуем никакой моделью. Проверка простая, по словам.
CHILD = re.compile(r"реб[её]н|\bдет(и|ей|ям|ск|ишк|вор)|школьни|подрост|малыш|малолет|девочк|"
                   r"мальчи[кш]|несовершеннолет|\bюн(ая|ую|ой|ые|ых|ый|ого)\b|лоли|"
                   r"\b(1[0-7]|[1-9])[- ]?(ти)?[- ]?(лет|год)|жасөспірім|\bбала(лар|ның)?\b|"
                   r"\bchild|\bkid(s|dy)?\b|\bteen|loli|shota|underage|\bminors?\b|school ?(girl|boy)|"
                   r"(little|young) (girl|boy)|\btoddler|\bbaby|pre-?teen|"
                   r"\b(1[0-7]|[1-9])[- ]?(years?[- ]?old|y/?o)\b", re.I)
SEXUAL = re.compile(r"эрот|\bгол(ый|ая|ое|ые|ых|ую|ой|ым|ыми|ого|ышом)\b|обнаж|раздет|без одежды|"
                    r"\bню\b|порн|секс|интим|нижн\w+ бель|жалаңаш|nude|naked|nsfw|\bsex|erotic|"
                    r"topless|undress|porn|lingerie|without clothes|18\+", re.I)
FORBIDDEN = "Такое не рисую: никакой эротики с участием детей."


def forbidden(prompt):
    return bool(CHILD.search(prompt) and SEXUAL.search(prompt))


def kind_of(key):
    return next((kind for kind, items in KINDS.items() if any(m["key"] == key for m in items)), "")


def find(key):
    return next((m for items in KINDS.values() for m in items if m["key"] == key), None)
