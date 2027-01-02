"""Глаз открыт или закрыт — по самой картинке. Сетка лица веки часто «недожимает», а маленькая сеть OCEC
(см. NOTICE.txt) смотрит на вырез глаза и отвечает вероятностью, что он открыт."""
from pathlib import Path

import numpy as np
from PIL import Image

from .liveness import LEFT_EYE, RIGHT_EYE

MODEL = Path(__file__).with_name("eyes.onnx")
SIZE = (40, 24)             # ширина и высота входа сети
AROUND = (1.15, .70)        # вырез: во сколько долей ширины глаза он шире и выше


class Eyes:
    def __init__(self):
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1
        self.session = onnxruntime.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])

    def open(self, picture, points):
        """(правый, левый) — насколько сеть уверена, что глаз открыт; None, если глаза слишком мелкие."""
        crops = []
        for a, b, _top, _low in (RIGHT_EYE, LEFT_EYE):
            across = points[b] - points[a]
            wide = float(np.linalg.norm(across))
            if wide < 12:
                return None
            x, y = (points[a] + points[b]) / 2
            w, h = wide * AROUND[0], wide * AROUND[1]
            crop = picture.crop((round(x - w / 2), round(y - h / 2), round(x + w / 2), round(y + h / 2)))
            crops.append(np.asarray(crop.resize(SIZE, Image.BILINEAR), np.float32).transpose(2, 0, 1) / 255)
        name = self.session.get_inputs()[0].name
        return tuple(float(v) for v in self.session.run(None, {name: np.stack(crops)})[0].ravel())
