"""Эффекты Cut на видеокарте: переходы, где движутся оба кадра, и сложные появления.

Один и тот же шейдер рисует плитку, предпросмотр и готовый файл. Нет видеокарты или она не взяла
шейдер — draw честно отвечает False, и вызвавший рисует простое растворение."""
import threading

from PySide6.QtCore import QCoreApplication, QPointF, QRectF, QSize, Qt, QThread
from PySide6.QtGui import QImage, QOffscreenSurface, QOpenGLContext, QPainter, QSurfaceFormat

from .. import journal
from .fxset import HEAD, SET

GROUPS = (("cam", "Камера"), ("light", "Свет"), ("mat", "Материя"), ("vol", "Объём"), ("dig", "Цифра"), ("opt", "Оптика"), ("el", "Стихии"), ("d3", "3D"))
STYLES = (("s_film", "Кино"), ("s_mood", "Настроение"), ("s_nat", "Природа"), ("s_dig", "Цифра"), ("s_art", "Рисунок"))
LONGEST = 1280          # в окне больше не считаем: глаз не заметит, а видеокарте легче
TRIANGLES, COLOUR = 0x0004, 0x4000

START = """
uniform sampler2D A,B,O; uniform float P,S,N; uniform vec2 R; out vec4 C;
#define PI 3.14159265
float K2, G;
"""
VERTEX = "void main(){gl_Position=vec4(vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.),0.,1.);}"
# смазка движения: кадр усредняется по «выдержке» S из N мгновений
SHUTTER = """
vec3 lit(vec2 u,float j){vec3 s=vec3(0);for(float i=0.;i<N;i++){float t=N>1.?clamp(P+((i+j)/N-.5)*S*smoothstep(0.,.08,P)*smoothstep(1.,.92,P),0.,1.):P;s+=clamp(fx(u,t),0.,1.);}return s/N;}
void main(){vec2 u=gl_FragCoord.xy/R;K2=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));G=0.;vec3 s=lit(u,K2);"""
SOLID = SHUTTER + "C=vec4(s,1);}"
# прозрачность: тот же кадр на чёрном и на белом; насколько разошлись, настолько сквозь клип видно
CLEAR = SHUTTER + "G=1.;vec3 w=lit(u,K2);float a_=1.-dot(w-s,vec3(1./3.));C=vec4(s,clamp(max(a_,max(s.r,max(s.g,s.b))),0.,1.));}"

# стиль: идёт всё время клипа, P здесь секунды, S — сила; прозрачное остаётся прозрачным
LOOK = """
void main(){vec2 u=gl_FragCoord.xy/R;K2=.5;G=0.;vec4 was=texture(A,u);C=vec4(mix(was.rgb,clamp(fx(u,P),0.,1.)*was.a,S),was.a);}"""

_spare, _gate, _own = [], threading.Lock(), threading.local()
_broken = False


def has(key):
    return key in SET


def alone(key):
    """Появление или исчезание, а не переход."""
    return SET[key][0] == "inn"


def style(key):
    """Эффект на весь клип, а не движение."""
    return key in SET and SET[key][0].startswith("s_")


def name(key):
    return SET[key][1]


def long(key):
    return SET[key][3]


def still(key):
    return SET[key][4]


def joins(group):
    return [(key, row[1]) for key, row in SET.items() if row[0] == group]


def kinds():
    return [(key, row[1], row[2]) for key, row in SET.items() if row[0] == "inn"]


def _format():
    wanted = QSurfaceFormat()
    wanted.setVersion(3, 3)
    wanted.setProfile(QSurfaceFormat.CoreProfile)
    return wanted


def main():
    """Мы в главном потоке окна?"""
    app = QCoreApplication.instance()
    return app is None or QThread.currentThread() is app.thread()


def ready():
    """Из главного потока: приготовить поверхность для потока сохранения, сам он её создать не может."""
    if QCoreApplication.instance() is None or not main():
        return
    with _gate:
        if not _spare:
            surface = QOffscreenSurface()
            surface.setFormat(_format())
            surface.create()
            _spare.append(surface)


def _tell(words):
    try:
        raise RuntimeError(words)
    except RuntimeError:
        journal.note()


class _Card:
    """Видеокарта одного потока: контекст, собранные шейдеры, последний прошлый кадр."""

    def __init__(self):
        from PySide6.QtOpenGL import QOpenGLVertexArrayObject
        ready()
        with _gate:
            self.surface = _spare.pop() if _spare else None
        ready()                                                        # следующая — потоку сохранения
        if self.surface is None or not self.surface.isValid():
            raise RuntimeError("нет поверхности")
        self.context = QOpenGLContext()
        self.context.setFormat(_format())
        if not self.context.create() or not self.context.makeCurrent(self.surface):
            raise RuntimeError("нет OpenGL 3.3")
        shape = self.context.format()
        if (shape.majorVersion(), shape.minorVersion()) < ((3, 0) if self.context.isOpenGLES() else (3, 3)):
            raise RuntimeError("старый OpenGL")
        self.version = "#version 300 es\nprecision highp float;\n" if self.context.isOpenGLES() else "#version 330 core\n"
        self.programs, self.kept, self.board = {}, None, None
        self.array = QOpenGLVertexArrayObject()
        self.array.create()
        self.context.doneCurrent()

    def program(self, key):
        from PySide6.QtOpenGL import QOpenGLShader, QOpenGLShaderProgram
        made = self.programs.get(key)
        if made is None:
            made = QOpenGLShaderProgram()
            body = START + HEAD + SET[key][7] + (LOOK if style(key) else CLEAR if alone(key) else SOLID)
            good = (made.addShaderFromSourceCode(QOpenGLShader.Vertex, self.version + VERTEX)
                    and made.addShaderFromSourceCode(QOpenGLShader.Fragment, self.version + body) and made.link())
            if not good:
                _tell(f"{key}: {made.log()[:300]}")
            made = self.programs[key] = made if good else False
        return made

    def texture(self, image):
        from PySide6.QtOpenGL import QOpenGLTexture
        image = image.convertToFormat(QImage.Format_RGBA8888_Premultiplied).mirrored(False, True)
        image.reinterpretAsFormat(QImage.Format_RGBA8888)              # цвет уже умножен на прозрачность: пусть так и останется
        made = QOpenGLTexture(image)
        made.setMinMagFilters(QOpenGLTexture.LinearMipMapLinear, QOpenGLTexture.Linear)
        made.setWrapMode(QOpenGLTexture.MirroredRepeat)
        return made

    def build(self, key):
        if not self.context.makeCurrent(self.surface):
            return False
        try:
            return bool(self.program(key))
        finally:
            self.context.doneCurrent()

    def shoot(self, key, p, before, after, power=None):
        """Кадр эффекта размером с after. before нужен только переходу."""
        from PySide6.QtOpenGL import QOpenGLFramebufferObject
        if not self.context.makeCurrent(self.surface):
            return None
        try:
            program = self.program(key)
            if not program:
                return None
            size, gl = QSize(after.size()), self.context.functions()
            if self.board is None or self.board.size() != size:
                self.board = QOpenGLFramebufferObject(size)
            new = self.texture(after)
            old = new
            if before is not None:
                if self.kept is None or self.kept[0] != before.cacheKey():
                    if self.kept:
                        self.kept[1].destroy()
                    self.kept = before.cacheKey(), self.texture(before)
                old = self.kept[1]
            self.board.bind()
            gl.glViewport(0, 0, size.width(), size.height())
            gl.glDisable(0x0BE2)                                       # смешивать нечего: кадр пишем целиком
            program.bind()
            for unit, (name, picture) in enumerate((("A", old), ("B", new), ("O", new))):
                picture.bind(unit)
                program.setUniformValue1i(program.uniformLocation(name), unit)
            _, _, _, _, _, shutter, times, _ = SET[key]
            for name, value in (("P", p), ("S", shutter if power is None else power), ("N", times)):
                program.setUniformValue1f(program.uniformLocation(name), float(value))
            program.setUniformValue(program.uniformLocation("R"), QPointF(size.width(), size.height()))
            self.array.bind()
            gl.glDrawArrays(TRIANGLES, 0, 3)
            self.array.release()
            program.release()
            self.board.release()
            image = self.board.toImage()
            new.destroy()
            return image
        finally:
            self.context.doneCurrent()

    def close(self):
        if self.context.makeCurrent(self.surface):
            if self.kept:
                self.kept[1].destroy()
            self.programs.clear()
            self.array.destroy()
            self.board = self.kept = None
            self.context.doneCurrent()


def _card():
    global _broken
    if _broken or QCoreApplication.instance() is None or getattr(_own, "failed", False):
        return None
    card = getattr(_own, "card", None)
    if card is None:
        try:
            card = _own.card = _Card()
        except Exception:                                              # старый драйвер, удалённый рабочий стол
            _broken, _own.failed = _broken or main(), True
            journal.note()
            return None
        app = QCoreApplication.instance()
        if QThread.currentThread() is app.thread():
            app.aboutToQuit.connect(done)
    return card


def done():
    """Поток закончил рисовать: вернуть поверхность следующему."""
    card, _own.card = getattr(_own, "card", None), None
    if card is not None:
        card.close()
        with _gate:
            _spare.append(card.surface)


def built(key):
    """Шейдер уже собран: плитку можно рисовать, не задерживая окно."""
    card = getattr(_own, "card", None)
    return _broken or card is not None and key in card.programs


def build(key):
    card = _card()
    return card is not None and card.build(key)


def draw(painter, canvas, key, p, plain, before=None):
    """Нарисовать эффект на весь canvas. plain(painter) рисует клип как он стоит; before — прошлый кадр, картинка во весь canvas.

    False: не вышло, рисуйте по-простому."""
    card = _card()
    if card is None or canvas.isEmpty():
        return False
    device = painter.device()
    exact = isinstance(device, QImage)
    k = abs(painter.combinedTransform().m11()) or 1.0
    if not exact:
        k = min(max(1.0, device.devicePixelRatioF() if device is not None else 1.0), LONGEST / max(canvas.width(), canvas.height()))
    wide, high = max(2, round(canvas.width() * k)), max(2, round(canvas.height() * k))
    after = QImage(wide, high, QImage.Format_RGBA8888_Premultiplied)
    after.fill(Qt.transparent)
    if before is not None and not alone(key):
        after.fill(Qt.black)
    p2 = QPainter(after)
    p2.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p2.scale(wide / canvas.width(), high / canvas.height())
    p2.translate(-canvas.topLeft())
    plain(p2)
    p2.end()
    # не ровно 0 и 1: степень от чуть отрицательного синуса на части видеокарт даёт чёрный кадр
    image = card.shoot(key, max(.0005, min(.9995, p)), None if alone(key) else before, after)
    if image is None or image.isNull():
        return False
    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawImage(QRectF(canvas), image)
    painter.restore()
    return True


def look(image, key, seconds, power=1.0):
    """Картинка в стиле key. Не вышло — та же картинка."""
    card = _card()
    if card is None or image.isNull() or power <= 0:
        return image
    done_ = card.shoot(key, float(seconds), None, image, max(0.0, min(1.0, power)))
    return image if done_ is None or done_.isNull() else done_


_posters = {}


def poster(key, box, ratio, source, paint):
    """Неподвижная плитка: считаем один раз за запуск. paint(painter, rect) рисует её, когда готовой нет."""
    mark = key, round(box.width()), round(box.height()), ratio, source
    image = _posters.get(mark)
    if image is None:
        if len(_posters) > 400:
            _posters.clear()
        image = QImage(max(2, round(box.width() * ratio)), max(2, round(box.height() * ratio)), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(image.width() / box.width(), image.height() / box.height())
        paint(p, QRectF(0, 0, box.width(), box.height()))
        p.end()
        _posters[mark] = image
    return image
