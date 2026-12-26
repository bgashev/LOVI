"""Темп словами: сколько это ударов в минуту. Числа — середины привычных границ, чтобы партитура сразу звучала похоже."""
import re
import unicodedata

PACE = {
    "larghissimo": 26, "grave": 40, "largo": 50, "lento": 56, "lent": 56, "larghetto": 62, "adagio": 68, "adagietto": 72,
    "langsam": 56, "andante": 80, "andantino": 86, "gehend": 80, "ruhig": 72, "moderato": 108, "maestoso": 88, "massig": 100,
    "mässig": 100, "mäßig": 100, "modere": 100, "modéré": 100, "allegretto": 116, "allegramente": 126, "anime": 126, "animé": 126,
    "bewegt": 116, "belebt": 120, "munter": 126, "lebhaft": 138, "allegro": 132, "geschwind": 132, "schnell": 152, "rasch": 144,
    "drängend": 126, "agitato": 138, "vivace": 160, "vif": 152, "vivo": 160, "vivacissimo": 172, "presto": 180, "prestissimo": 200,
    "slowly": 60, "moderately": 104, "fast": 144, "медленно": 56, "умеренно": 100, "спокойно": 76, "подвижно": 116, "скоро": 140,
    "быстро": 144, "оживлённо": 130,
}
LESS, MORE = ("poco", "etwas", "un peu", "немного"), ("molto", "assai", "sehr", "très", "очень")


def bare(word):
    """Слово без ударений, умляутов и знаков: мелкие буквы чаще теряют именно их."""
    word = unicodedata.normalize("NFD", word.lower().replace("ß", "ss"))
    return re.sub(r"[\W\d_]", "", "".join(c for c in word if not unicodedata.combining(c)))


KNOWN = {bare(k): v for k, v in PACE.items()}


def pace_of(text):
    """Темп по словам или None. Число в самой надписи важнее слов."""
    number = re.search(r"=\s*(\d{2,3})\b", text)
    if number and 20 <= int(number[1]) <= 300:
        return int(number[1])
    words = [bare(w) for w in text.split()]
    own = next((KNOWN[w] for w in words if w in KNOWN), None)
    if own is None:
        return None
    slow = own < 90
    if any(bare(w) in words for w in MORE):
        own *= .9 if slow else 1.1
    return round(own)
