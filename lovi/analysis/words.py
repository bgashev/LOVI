"""«Расшифровка»: речь из аудио и видео в текст по абзацам. Всё считает сам компьютер.

Русский — GigaAM v3 (сразу с пунктуацией), казахский — GigaAM Multilingual (та же, что в
диктовке), английский — Whisper turbo. Тишину и паузы находит Silero VAD."""
import difflib
import json
import os
import re
import subprocess
import tempfile
import textwrap
from pathlib import Path

from ..lazynp import np

from .. import convert
from ..llm import hear
from ..toolwork import Cancelled, Failed

RATE = 16000
LONGEST = 3 * 3600          # секунд записи за один раз
PIECE = 22.0                # кусок для модели не длиннее: все три читают до 30 секунд
JOIN = .6                   # паузу короче оставляем внутри куска
PARAGRAPH, WIDE = 1.5, 550  # новый абзац: после долгой паузы или набрав столько знаков
GITHUB = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
VAD = ("silero_vad.onnx", 643854)
LANGUAGES = (("auto", "Авто"), ("ru", "Русский"), ("kk", "Қазақша"), ("en", "English"))
NAMES = dict(LANGUAGES)


def _model(key, name, archive, size):
    return {"key": key, "name": name, "archive": (GITHUB + archive, size),
            "extra": [(GITHUB + VAD[0], VAD[0], VAD[1])]}


RUSSIAN = _model("stt-ru", "Расшифровка: русский",
                 "sherpa-onnx-nemo-transducer-punct-giga-am-v3-russian-2025-12-16.tar.bz2", 170197019)
ENGLISH = _model("stt-en", "Расшифровка: английский", "sherpa-onnx-whisper-turbo.tar.bz2", 563790207)
SPEECH = {"key": "stt-vad", "name": "Расшифровка: паузы", "files": [(GITHUB + VAD[0], VAD[0], VAD[1])]}
MODELS = {m["key"]: m for m in (RUSSIAN, ENGLISH, SPEECH)}
SIZES = {"stt-ru": "170 МБ", "stt-en": "565 МБ", hear.KEY: hear.SIZE, "stt-vad": "1 МБ"}


def find(key):
    return MODELS.get(key)


def needed(language):
    """Ключи моделей, без которых этот язык не расшифровать."""
    return {"ru": ("stt-ru",), "en": ("stt-en",), "kk": (hear.KEY, "stt-vad"),
            "auto": (hear.KEY, "stt-ru")}[language]


def missing(store, language):
    return [key for key in needed(language) if not store.path(key)]


def read(path):
    """Звук файла: моно 16 кГц."""
    result = subprocess.run(
        [convert.tool(), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-map", "0:a:0",
         "-t", str(LONGEST), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or len(result.stdout) < 4 * RATE // 4:
        raise Failed("в файле нет звука или он повреждён")
    return np.frombuffer(result.stdout, np.float32).copy()


def _file(folder, mask):
    found = sorted(Path(folder).rglob(mask))
    if not found:
        raise Failed("модель распознавания повреждена, скачай её ещё раз")
    return str(found[0])


def spans(audio, vad_file):
    """Где говорят: [(начало, конец)] в отсчётах."""
    import sherpa_onnx
    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = vad_file
    config.silero_vad.threshold = .4
    config.silero_vad.min_silence_duration = .25
    config.silero_vad.min_speech_duration = .2
    config.silero_vad.max_speech_duration = PIECE - 2
    config.sample_rate = RATE
    detector = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=60)
    window, found = config.silero_vad.window_size, []

    def collect():
        while not detector.empty():
            start = detector.front.start
            found.append((start, start + len(detector.front.samples)))
            detector.pop()

    for i in range(0, len(audio), window):
        chunk = audio[i:i + window]
        if len(chunk) < window:
            chunk = np.pad(chunk, (0, window - len(chunk)))
        detector.accept_waveform(chunk)
        collect()
    detector.flush()
    collect()
    return found


def pieces(found, total):
    """Соседние отрезки речи склеиваем: модели нужен контекст для знаков препинания."""
    margin, joined = RATE // 5, []
    for start, end in found:
        if joined and start - joined[-1][1] <= JOIN * RATE \
                and end - joined[-1][0] <= PIECE * RATE:
            joined[-1][1] = end
        else:
            joined.append([start, end])
    out = []
    for i, (start, end) in enumerate(joined):  # поля не должны залезать на соседний кусок
        left = max(joined[i - 1][1] if i else 0, start - margin)
        right = min(joined[i + 1][0] if i + 1 < len(joined) else total, end + margin)
        out.append((left, right))
    return out


def paragraphs(parts):
    """[(начало, конец, текст)] в секундах → абзацы {"start", "end", "text", "parts"}."""
    out = []
    for start, end, words in parts:
        words = words.strip()
        if not words:
            continue
        last = out[-1] if out else None
        fresh = last is None or start - last["end"] >= PARAGRAPH \
            or len(last["text"]) >= WIDE and last["text"][-1] in ".!?…"
        if fresh or len(last["text"]) >= WIDE * 2:
            out.append({"start": start, "end": end, "text": words, "parts": [[start, end, words]]})
        else:
            last["text"] += " " + words
            last["end"] = end
            last["parts"].append([start, end, words])
    return out


def language_of(text):
    """Какой это язык, по буквам того, что услышала многоязычная модель."""
    letters = [c for c in text.lower() if c.isalpha()]
    if not letters:
        return "ru"
    if sum("a" <= c <= "z" for c in letters) > len(letters) / 2:
        return "en"
    return "kk" if sum(c in "әғқңөұүһі" for c in letters) > len(letters) * .03 else "ru"


def _sherpa(language, folder):
    import sherpa_onnx
    if language == "ru":
        found = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=_file(folder, "encoder*.onnx"), decoder=_file(folder, "decoder*.onnx"),
            joiner=_file(folder, "joiner*.onnx"), tokens=_file(folder, "tokens.txt"),
            model_type="nemo_transducer", num_threads=4)
    else:
        found = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=_file(folder, "*encoder.int8.onnx"), decoder=_file(folder, "*decoder.int8.onnx"),
            tokens=_file(folder, "*tokens.txt"), language="en", num_threads=4)

    def recognize(audio):
        stream = found.create_stream()
        if language == "en":
            stream.set_option("max_tokens_per_second", "20")
        stream.accept_waveform(RATE, audio)
        found.decode_stream(stream)
        return stream.result.text.strip()

    def timed(audio):
        """(кусочки слов, их начало в секундах). У Whisper времени нет — пусто."""
        stream = found.create_stream()
        stream.accept_waveform(RATE, audio)
        found.decode_stream(stream)
        return list(stream.result.tokens), [float(t) for t in stream.result.timestamps]

    if language == "ru":
        recognize.timed = timed
    return recognize


def recognizer(language, store):
    key = needed(language)[0]
    path = store.path(key)
    if not path:
        raise Failed("модель распознавания ещё не скачана")
    folder = store.place(key)
    try:
        return hear.Recognizer(Path(path).parent) if language == "kk" else _sherpa(language, folder)
    except Failed:
        raise
    except Exception as error:
        raise Failed("модель распознавания не открылась, скачай её ещё раз") from error


def vad_file(store):
    for key in ("stt-ru", "stt-en", "stt-vad"):
        if store.path(key):
            found = sorted(store.place(key).rglob(VAD[0]))
            if found:
                return str(found[0])
    raise Failed("модель распознавания ещё не скачана")


def transcribe(path, store, language="auto", progress=lambda *_: None, cancelled=lambda: False,
               load=recognizer, find_speech=None):
    """{"language", "duration", "paragraphs"}. Тихий или немой файл — понятная ошибка."""
    progress(0.0, "Читаем файл")
    audio = read(path)
    progress(.03, "Ищу речь")
    found = pieces((find_speech or spans)(audio, None if find_speech else vad_file(store)),
                   len(audio))
    if not found:
        raise Failed("в записи не слышно речи")
    if language == "auto":
        progress(.06, "Определяю язык")
        probe = load("kk", store)
        sample = " ".join(probe(audio[a:b]) for a, b in found[:2])
        language = language_of(sample)
        if language == "en" and not store.path("stt-en"):
            raise Failed(f"запись на английском: скачай модель ({SIZES['stt-en']}) — "
                         "выбери язык English и запусти ещё раз")
    recognize = load(language, store)
    whole = sum(b - a for a, b in found)
    done, parts = 0, []
    for a, b in found:
        if cancelled():
            raise Cancelled()
        progress(.1 + .9 * done / whole,
                 f"Расшифровываю · {NAMES[language]} · {clock(a / RATE)} из "
                 f"{clock(len(audio) / RATE)}")
        parts.append((a / RATE, b / RATE, recognize(audio[a:b])))
        done += b - a
    result = paragraphs(parts)
    if not result:
        raise Failed("речь есть, но разобрать слова не получилось")
    return {"language": language, "duration": len(audio) / RATE, "paragraphs": result}


def clock(seconds):
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def plain(result):
    return "\n\n".join(p["text"] for p in result["paragraphs"])


def srt(result):
    def stamp(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    parts = [part for p in result["paragraphs"] for part in p["parts"]]
    return "".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{words}\n\n"
                   for i, (a, b, words) in enumerate(parts, 1))


CUE = 84  # знаков в одной реплике субтитров: две строки на экране


def subtitles(result):
    """SRT для экрана: длинные куски речи делим, время — по доле букв."""
    parts = []
    for paragraph in result["paragraphs"]:
        for start, end, text in paragraph["parts"]:
            lines = textwrap.wrap(text, CUE, break_long_words=False)
            total, at = sum(map(len, lines)), start
            for line in lines:
                till = at + (end - start) * len(line) / total
                parts.append((at, till, "\n".join(textwrap.wrap(line, CUE // 2 + 4,
                                                                break_long_words=False))))
                at = till
    return srt({"paragraphs": [{"parts": parts}]})


def mux(video, text, folder):
    """Видео с дорожкой субтитров внутри (картинка и звук не пережимаются)."""
    import imageio_ffmpeg

    stem, ext = os.path.splitext(os.path.basename(video))
    mp4 = ext.lower() in (".mp4", ".mov", ".m4v")
    target = str(convert.free_path(folder, f"{stem} — с субтитрами", ext[1:] if mp4 else "mkv"))
    with tempfile.TemporaryDirectory() as temp:
        track = os.path.join(temp, "subs.srt")
        Path(track).write_text(text, encoding="utf-8")
        done = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error", "-i", video, "-i", track,
             "-map", "0:v", "-map", "0:a?", "-map", "1:0", "-c", "copy", "-c:s",
             "mov_text" if mp4 else "srt", target],
            capture_output=True, creationflags=0x08000000 if os.name == "nt" else 0)
    if done.returncode or not os.path.isfile(target):
        raise Failed("не получилось вшить субтитры в это видео")
    return target


# --- корректура и «Кратко» языковой моделью ------------------------------------------
PROOF = ("Ты корректор. Тебе дают расшифровку речи. Расставь знаки препинания и заглавные буквы, "
         "исправь явные орфографические ошибки. Слова не добавляй, не убирай, не заменяй и не "
         "переставляй, ничего не сокращай и не комментируй. Верни только исправленный текст.")
BRIEF = ("Сделай краткую выжимку расшифровки на языке оригинала: главное в одном-двух "
         "предложениях, затем пункты списком. Только то, что есть в тексте, без домыслов.")


def _words(text):
    return re.findall(r"\w+", text.lower().replace("ё", "е"))


def faithful(before, after):
    """Корректура не должна менять слова: знаки, регистр, слитно-раздельно и опечатки — можно."""
    a, b = _words(before), _words(after)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        old, new = a[i1:i2], b[j1:j2]
        if "".join(old) == "".join(new):
            continue
        if len(old) == len(new) and all(
                len(x) > 3 and not x.isdigit()
                and difflib.SequenceMatcher(None, x, y).ratio() >= .8 for x, y in zip(old, new)):
            continue
        return False
    return True


def proofread(result, ask, progress=lambda *_: None, cancelled=lambda: False):
    """ask(указание, текст) → ответ модели. Абзац, где модель переписала слова, не берём."""
    changed, refused = [], 0
    total = len(result["paragraphs"])
    for i, item in enumerate(result["paragraphs"]):
        if cancelled():
            raise Cancelled()
        progress(i / total, f"Корректура · абзац {i + 1} из {total}")
        answer = ask(PROOF, item["text"]).strip()
        if answer and faithful(item["text"], answer):
            changed.append({**item, "text": answer})
        else:
            refused += 1
            changed.append(item)
    return {**result, "paragraphs": changed, "refused": refused}


def brief(result, ask, progress=lambda *_: None, cancelled=lambda: False, limit=6000):
    """Длинную запись пересказываем частями, потом сводим."""
    chunks, current = [], ""
    for item in result["paragraphs"]:
        if current and len(current) + len(item["text"]) > limit:
            chunks.append(current)
            current = ""
        current += item["text"][:limit] + "\n"
    chunks.append(current)
    notes = []
    for i, chunk in enumerate(chunks):
        if cancelled():
            raise Cancelled()
        progress(i / (len(chunks) + 1), "Пишу выжимку")
        notes.append(ask(BRIEF, chunk).strip())
    if len(notes) == 1:
        return notes[0]
    return ask(BRIEF, "\n\n".join(notes)[:limit * 2]).strip()


# --- сохранённые расшифровки ------------------------------------------------------------
def save(path, result):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


def load_saved(path):
    try:
        result = json.loads(Path(path).read_text(encoding="utf-8"))
        return result if result.get("paragraphs") else None
    except (OSError, ValueError, AttributeError):
        return None


# --- просьба из чата -------------------------------------------------------------------
ASKED = re.compile(r"расшифр|транскриб|транскрипц|стенограм|\b(в|как) текст(ом)?\b|"
                   r"текст(ом)? (из|с|этого|этой)\b|что (тут |здесь |там )?говор|"
                   r"что (сказано|говорится)", re.I)
SUBS = re.compile(r"субтитр|\bsrt\b", re.I)
ORDER = re.compile(r"сдела|созда|добав|вшей|вшить|налож|нужн|давай|сгенер|напиши|теперь", re.I)
MUX = re.compile(r"вшей|вшить|в (само |это )?видео|внутр|дорожк", re.I)
SHORT = re.compile(r"перескаж|вкратце|\bкратк|выжимк|саммари|о ч[её]м", re.I)
CAREFUL = re.compile(r"коррект|без ошибок|грамотн|вычита", re.I)


def wanted(question):
    """Что сделать с приложенной записью: None — это не просьба о тексте.

    Пустое сообщение с записью тоже значит «дай текст»."""
    said = question.strip()
    subs = bool(SUBS.search(said))
    if said and not (subs or ASKED.search(said) or SHORT.search(said)):
        return None
    language = "kk" if re.search("казах|қазақ", said, re.I) else \
        "en" if re.search("англ|english", said, re.I) else \
        "ru" if re.search(r"на русском|по-русски", said, re.I) else "auto"
    return {"language": language, "brief": bool(SHORT.search(said)),
            "proof": bool(CAREFUL.search(said)), "subs": subs,
            "mux": subs and bool(MUX.search(said))}
