"""Что за файл лежит в карточке: «Только голос», «Без голоса», «Оригинал». Имена у таких файлов почти
одинаковые и длинные, поэтому роль пишется крупно, а имя уходит в подпись. Без Qt."""
import os
import re

ORIGINAL = ("music", "Оригинал")
PART = re.compile(r"\((минус|голос)\)( \d+)?$")
PARTS = {"минус": ("speaker", "Без голоса · минус"), "голос": ("mic", "Только голос")}
NOTES = {".pdf": ("sheet", "Ноты"), ".mid": ("list", "MIDI"), ".lovinotes": ("pencil", "Для нотного редактора")}
BY_STEP = {
    "clean_voice": ("mic", "Чистый голос"), "voice_style": ("mic", "Обработанный голос"),
    "sound": ("speaker", "Звук обработан"), "trim": ("scissors", "Фрагмент"), "compress": ("fit", "Сжатая копия"),
    "transcribe": ("text", "Расшифровка"), "remove_background": ("image", "Без фона"),
    "upscale": ("image", "Увеличенное"), "erase_object": ("image", "Без лишнего"), "vectorize": ("shape", "Вектор"),
    "read_aloud": ("speaker", "Озвучка"), "video_edit": ("video", "Готовое видео"), "pack": ("pack", "Архив"),
    "photo_filter": ("image", "С фильтром"), "photo_adjust": ("image", "Поправленное"),
}
SOUNDS = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac")


def _part(path):
    found = PART.search(os.path.splitext(os.path.basename(path))[0])
    return PARTS[found.group(1)] if found else None


def made_by(key, path):
    """(значок, роль) файла, который отдал шаг key; None — говорить нечего."""
    ext = os.path.splitext(path)[1].lower()
    if key == "remove_voice":
        return _part(path)
    if key == "download":
        return ("video" if ext in (".mp4", ".mkv", ".webm", ".mov") else ORIGINAL[0] if ext in SOUNDS else "image", ORIGINAL[1])
    if key in ("piano_notes", "analyze_audio"):
        if ext in SOUNDS:
            return ("speaker", "Запись с роялем")
        if key == "piano_notes" and ext in NOTES:
            return NOTES[ext]
        for word, role in (("разбор", ("text", "Разбор песни")), ("аккорды", ("music", "Аккорды")),
                           ("маркеры", ("list", "Темп и метки для DAW"))):
            if f"— {word}" in os.path.basename(path):
                return role
    if key == "convert":
        return ("music" if ext in SOUNDS else "file", f"В формате {ext[1:].upper()}")
    return BY_STEP.get(key)


def mark(made, key, files):
    """Запомнить роли файлов шага: карточка живёт в разговоре и после перезапуска."""
    known = made.setdefault("roles", {})
    for path in files or []:
        role = made_by(key, path) if isinstance(path, str) else None
        if role:
            known[path] = list(role)


def of(made):
    """{файл: (значок, роль)} для карточки. Пусто, когда и так ясно: файл один или все одного рода."""
    files = made.get("files", [])
    known = {p: tuple(made.get("roles", {}).get(p) or _part(p) or ()) for p in files}
    split = any(_part(p) for p in files)
    if split:   # старые карточки ролей не помнят: рядом с дорожками лежит то, из чего их сделали
        for path in files:
            if not known[path] and os.path.splitext(path)[1].lower() in SOUNDS:
                known[path] = ORIGINAL
    known = {p: role for p, role in known.items() if role}
    return known if split or len(set(known.values())) > 1 else {}
