"""Перенос памяти из другой нейросети: готовый запрос и разбор ответа.

Человек копирует запрос, вставляет его в ChatGPT, Gemini или Claude (где его уже знают), а
ответ приносит сюда. Формат ответа строгий — заголовок категории и строки со знаком «-»:
так разбор не угадывает, а просто читает."""
import re

from .persona import CATEGORIES

LIMIT = 200   # столько знаков в одной записи памяти

PROMPT = (
    "Ты хорошо меня знаешь по нашим разговорам. Собери всё, что ты обо мне помнишь, чтобы я "
    "перенёс это в другую программу. Напиши по-русски, коротко, одним сообщением и строго в "
    "таком виде: заголовок категории (один из списка ниже), под ним строки, каждая начинается "
    "со знака «-» и содержит ОДИН факт обо мне, не длиннее одной фразы.\n\n"
    + "\n".join(CATEGORIES) + "\n\n"
    "Правила:\n"
    "— только то, что я говорил сам или что ясно из разговоров; ничего не выдумывай и не "
    "угадывай;\n"
    "— факты, а не оценки моего характера;\n"
    "— если по категории ничего нет, пропусти её;\n"
    "— НЕ пиши пароли, номера карт и документов, адреса проживания, телефоны и почты;\n"
    "— без вступления и без заключения, только список.")

# если в ответе нет заголовков, факт попадёт сюда
DEFAULT = "Основное"


def clean(line):
    line = re.sub(r"^[\s>*#\-–—•·●▪◦\d.)]+", "", line.strip())   # маркер списка, номер, «#»
    return re.sub(r"[*_`]+", "", line).strip()


def heading(line):
    """Название категории, если строка — заголовок."""
    bare = clean(line).rstrip(":：").strip().lower().replace("ё", "е")
    for name in CATEGORIES:
        if bare == name.lower().replace("ё", "е"):
            return name
    return ""


def parse(text):
    """[(категория, факт)] из ответа другой нейросети."""
    found, category = [], DEFAULT
    for raw in text.splitlines():
        if not raw.strip():
            continue
        named = heading(raw)
        if named and not re.match(r"^\s*[-–—•*]\s+\S", raw):
            category = named
            continue
        fact = clean(raw)
        if len(fact) < 3 or fact.endswith(":"):
            continue
        # «Основное: меня зовут Влад» — категория прямо в строке
        for name in CATEGORIES:
            match = re.match(rf"^{re.escape(name)}\s*[:：—–-]\s*(\S.*)$", fact, re.I)
            if match:
                category, fact = name, match.group(1).strip()
                break
        found.append((category, fact[:LIMIT]))
    return found


def apply(memory, text):
    """Добавить в память. Вернёт (добавлено, пропущено): повторы и пароли пропускаются."""
    added = skipped = 0
    for category, fact in parse(text):
        if memory.add(category, fact):
            added += 1
        else:
            skipped += 1
    return added, skipped
