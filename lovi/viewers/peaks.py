"""Волна файла для перемотки: громкость по кусочкам, считает FFmpeg."""
import subprocess

import numpy as np

from .. import engine

RATE, COUNT, LONGEST = 4000, 260, 45 * 60


def read(path):
    """[0..1] × COUNT или []: звука нет или файл не читается."""
    try:
        ran = subprocess.run(
            [engine.ffmpeg_path(), "-v", "error", "-nostdin", "-i", path, "-vn", "-t", str(LONGEST), "-ac", "1",
             "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True, timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError, TypeError):
        return []
    sound = np.abs(np.frombuffer(ran.stdout[:len(ran.stdout) // 2 * 2], np.int16).astype(np.float32))
    if len(sound) < COUNT * 4:
        return []
    edges = np.linspace(0, len(sound), COUNT + 1).astype(int)
    level = np.array([np.sqrt(np.mean(sound[a:b] ** 2)) for a, b in zip(edges, edges[1:])])
    top = float(np.percentile(level, 98))
    return [] if top < 20 else [round(float(v), 3) for v in np.clip(level / top, 0, 1) ** .8]
