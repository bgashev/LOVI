"""Собирает lovi/hotkey/letters.json: какие тройки букв бывают в русском и английском. Тексты только свои и
из справки Python; наружу попадают одни частоты троек, самих текстов в файле нет."""
import collections, glob, json, math, os, pydoc, re, sys
HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
def grams(words):
    count = collections.Counter()
    for w, n in words.items():
        w = f"^{w}$"
        for i in range(len(w) - 2):
            count[w[i:i + 3]] += min(n, 6)              # редкие слова важны не меньше частых
    total = sum(count.values())
    return {g: round(-math.log2(n / total), 1) for g, n in count.items() if n > 1}
ru, en = collections.Counter(), collections.Counter()
for path in glob.glob(os.path.join(HOME, "**", "*.py"), recursive=True) + glob.glob(os.path.join(HOME, "**", "*.md"), recursive=True):
    text = open(path, encoding="utf-8", errors="ignore").read().lower()
    ru.update(re.findall(r"(?<![\w])[а-яё]{2,}(?![\w])", text))
for name in list(sys.stdlib_module_names):
    path = os.path.join(os.path.dirname(os.__file__), name + ".py")
    if os.path.exists(path):
        text = open(path, encoding="utf-8", errors="ignore").read()
        for doc in re.findall(r'"""(.*?)"""', text, re.S) + re.findall(r"#(.*)", text):
            en.update(re.findall(r"(?<![\w.])[a-z]{2,}(?![\w(.])", doc.lower()))
en = collections.Counter({w: n for w, n in en.items() if n > 1 or len(w) > 4})
made = {"ru": grams(ru), "en": grams(en), "ru_words": sorted(w for w, n in ru.items() if len(w) <= 4 and n > 5), "en_words": sorted(w for w, n in en.items() if len(w) <= 4 and n > 12)}
json.dump(made, open(os.path.join(HOME, "lovi", "hotkey", "letters.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(len(ru), len(en), {k: len(v) for k, v in made.items()})
