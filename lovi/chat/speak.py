"""Начитка: текст → голос самого компьютера (WAV в памяти). Без интернета."""
import io
import os
import subprocess
import tempfile
import wave

MOST = 900   # букв: примерно минута речи, дальше голосовое не влезет


def synth(text):
    """(wav, секунды) или OSError с понятной причиной. Долгое: звать из потока."""
    from .. import convert, toolwork
    from ..llm.actions import _say_to_file
    text = text.strip()[:MOST]
    if not text:
        raise OSError("Нечего читать")
    low = text.lower()
    russian = sum("а" <= c <= "я" for c in low) >= sum("a" <= c <= "z" for c in low)
    with tempfile.TemporaryDirectory() as temp:
        source, target = os.path.join(temp, "text.txt"), os.path.join(temp, "voice.wav")
        with open(source, "w", encoding="utf-8") as file:
            file.write(text)
        try:
            command, env = _say_to_file(source, target, russian)
            done = subprocess.run(command, env=env, timeout=90, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, creationflags=convert.NO_WINDOW)
            if done.returncode or not os.path.isfile(target):
                raise OSError("Системный голос не смог прочитать")
            with open(target, "rb") as file:
                data = file.read()
            with wave.open(io.BytesIO(data)) as sound:
                seconds = sound.getnframes() / max(1, sound.getframerate())
        except toolwork.Failed:
            raise OSError("На компьютере нет системного голоса")
        except (subprocess.SubprocessError, wave.Error, EOFError):
            raise OSError("Системный голос не смог прочитать")
    return data, seconds
